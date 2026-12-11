-- Script by _Timberwolf_
-- Patched for per-unit messaging and multiplayer-safe unit-state behaviour
-- Integrated manual targeting by emitter group with dynamic F10 list
-- UPDATED: Defensive missile spoof/delete logic + F10 toggle + XMIT message
-- UPDATED (Channel presets): Loadout-driven jammer channels + F10 PRESETS (OFF/BAL/DEF) + feedback
-- UPDATED (UI cleanup): COMPACT/FULL display modes, reduced header spam, hide TRACKING state
-- UPDATED (User request): COMPACT header always on top + DISPLAY MODE moved to SCRIPT -> MESSAGES
-- UPDATED (User request): NGJ (ALQ-249) offensive jamming limited to forward/aft sectors only
-- UPDATED (User request): Removed ship/naval range cap for jammer (ships use normal maxJamRangeNm)
-- UPDATED (User request): Simplified weighted jamming model for offensive + defensive ECM
-- UPDATED (User request): Defensive missile spoof/delete cleaned: probability-only + hard range gate
-- UPDATED v1.52: Added configurable visual explosion effect for spoofed/deleted missiles
-- UPDATED v1.63: RWR/HTS root menu + sticky mode with stale markers
-- UPDATED v1.65: F10 menu restructured (XMIT / TARGETING / RWR-HTS / STATUS / ADVANCED)
-- UPDATED v1.64: Removed confirmed redundant code paths and unused legacy fields
-- UPDATED (User request): Defensive ECM now ties into BAND + POWER (range + cooldown + pJam bandFactor)
-- UPDATED (User request): OFFENSIVE: channel-driven capacity only (1 pod = 1 group), NO dilution/maxTargets in OFF probability
-- UPDATED (User request): DEFENSIVE: remove dilution/strength term from probability (channels affect cooldown/envelope only)
-- UPDATED (User request): Offensive plateau model:
--   NGJ / ALQ-249 ~= 90% between 25-40 NM
--   ALQ-99      ~= 70% between 25-40 NM
--   smooth ramp from burn-through to 25 NM, smooth taper after 40 NM
-- UPDATED v2.0: Jamming rework - group-level ROE hold, per-group JAMMED/REACQ cycle, enemy-only targeting,
--   LOS check, missile break-lock, single-roll defensive spoof with per-pod channel slots, protected timers
-- UPDATED: Individual radar selection and emission control; group AI and missile guidance stay with DCS.
--todo:
--tune the offesinve bit
--menu opruimen--
--banden
--grouptype ipv namen laten zien
--Threat lib?

-- CONFIG
local NAME_PREFIX="[EA-18G]"
local HEARTBEAT_SEC=10
local NORM_STATUS_REFRESH_SEC=6
local EA_TICK_SEC=2.0
local RANGE_MULTIPLIER=0.7
local SCAN_EVERY_N_TICKS=1
local MAX_EMITTERS_CONSIDERED=180

-- MANUAL TARGETING
local MANUAL_MENU_REFRESH_SEC=2
local MANUAL_MENU_MAX_ITEMS=20

-- Missile warning only. Does NOT control spoof/delete range.
local MISSILE_WARNING_RANGE_NM=10

-- Visual explosion effect for spoofed/deleted missiles.
-- Set to 0 to disable. Small values recommended: 10.
local MISSILE_SPOOF_EXPLOSION_POWER=10

local AIR_EFFECT_RANGE_NM=30
local AIR_EVENT_COOLDOWN=20
local AIR_MAX_EVENTS_PER_TICK=2

-- UI / status behaviour
local COMPACT_HEADER_EVERY_SEC=15
local COMPACT_SAM_LINES_MAX=8
local FULL_SAM_LINES_MAX=20

-- =========================================================
-- v2.0 JAMMING REWORK - GAMEPLAY CONFIG
-- =========================================================
-- Offensive jam controls one enemy radar UNIT's emission. DCS owns battery behaviour.
-- Cycle per radar: JAMMED (emission disabled) -> REACQ window -> re-roll.
local REQUIRE_LOS=true             -- jammer needs terrain line-of-sight to the emitter
local LOS_EMITTER_OFFSET_M=12      -- antenna height assumed above emitter point
local STICKY_BONUS=0.25            -- AUTO targeting: keep assigned radars unless something is clearly better
local EMITTER_CACHE_SEC=1.5        -- emitter scan cache (performance)

-- Defensive (missile spoof)
local DEF_TICK_SEC=0.5             -- missile logic runs faster than the 2 s EA tick
local DEF_PROTECT_FLIGHT=true      -- also defend other aircraft in the jammer's own group

-- AI aircraft effect
local AIR_JAM_ENABLED=true

local _rand=nil
do
  if type(math)=="table" and type(math.random)=="function" then
    _rand=function() return math.random() end
  else
    local seed=tonumber(timer.getTime() or 1) or 1
    _rand=function() seed=(1103515245*seed+12345)%2147483648 return seed/2147483648 end
  end
end

local function randf(a,b) return a+_rand()*(b-a) end
local function clamp(x,a,b) if x<a then return a end if x>b then return b end return x end
local function clamp01(x) return clamp(x or 0,0.0,1.0) end

-- =========================================================
-- Simplified Jammer Model
-- =========================================================
local SIMP_JAM={
  -- Defensive weights are still kept for legacy/normalised combiner.
  -- OFFENSIVE pJam does not use dilution/channel strength.
  -- DEFENSIVE pJam (missile disruption) also no longer uses dilution/strength.
  W_R=0.35, W_G=0.18, W_D=0.18, W_B=0.20, W_E=0.09,

  -- Extra weight: NGJ directional/aspect factor.
  W_A=0.15,

  -- Defensive missile spoof/delete envelope.
  -- HARD-GATED in runMissileDefense().
  -- Change DEF_MAX_NM to edit defensive delete range.
  DEF_BURN_NM=2.0,
  DEF_MAX_NM=8.0,

  -- Defensive throughput limiter.
  -- 1 DEF channel = max 1 successful missile defeat per 10 seconds.
  DEF_KILL_BASE_SEC=10.0,
  DEF_KILL_EXTRA_GAIN=0.75,
}

local function hasNGJ(st) return st and st.loadout and string.find(tostring(st.loadout),"ALQ249")~=nil end

local function rangeFactor(rangeNm,burnNm,maxNm)
  if not rangeNm or not burnNm or not maxNm then return 0 end
  if maxNm<=burnNm then return 0 end
  if rangeNm<=burnNm then return 0 end
  if rangeNm>=maxNm then return 0 end
  local mid=burnNm+0.55*(maxNm-burnNm)
  if rangeNm<=mid then return clamp01((rangeNm-burnNm)/math.max(0.01,(mid-burnNm))) end
  return clamp01((maxNm-rangeNm)/math.max(0.01,(maxNm-mid)))
end

local function geometryFactor(relDeg)
  if relDeg==nil then return 0.75 end
  relDeg=relDeg%360
  if (relDeg<=30 or relDeg>=330) or (relDeg>=150 and relDeg<=210) then return 1.0 end
  if (relDeg>=60 and relDeg<=120) or (relDeg>=240 and relDeg<=300) then return 0.5 end
  return 0.75
end

local function dirAlignFactor(st,relDeg)
  if not st or relDeg==nil then return 0.75 end
  local d=st.dir
  if d=="AUTO" and st._autoDir and st._autoDir~="AUTO" then d=st._autoDir end
  if d=="AUTO" then return 0.85 end
  relDeg=relDeg%360
  if d=="FORWARD" then return ((relDeg<=60 or relDeg>=300) and 1.0) or 0.5 end
  if d=="AFT" then return ((relDeg>=120 and relDeg<=240) and 1.0) or 0.5 end
  if d=="RIGHT" then return ((relDeg>=30 and relDeg<=150) and 1.0) or 0.5 end
  if d=="LEFT" then return ((relDeg>=210 and relDeg<=330) and 1.0) or 0.5 end
  return 0.75
end

-- Stronger band contrast
local function bandFactor(st,emitterBand)
  if not st then return 0.8 end
  if st.band=="BOTH" then return 0.8 end
  if st.band=="S-BAND" then return (emitterBand=="S") and 1.2 or 0.4 end
  if st.band=="X-BAND" then return (emitterBand=="X") and 1.2 or 0.4 end
  return 0.8
end


-- Offensive pJam.
-- Channels do NOT affect probability.
-- Channels only decide how many emitter groups can be engaged.

-- NEW: Defensive pJam WITHOUT dilution/strength term (matches offensive philosophy).
-- Channels affect ONLY: cooldown + envelope; probability is driven by R/G/B/E/A.
local function simplifiedPjamDefNoD(R,G,B,E,A)
  local WR=SIMP_JAM.W_R or 0.35
  local WG=SIMP_JAM.W_G or 0.20
  local WB=SIMP_JAM.W_B or 0.15
  local WE=SIMP_JAM.W_E or 0.10
  local WA=SIMP_JAM.W_A or 0.10
  local sum=WR+WG+WB+WE+WA
  if sum<=0.0001 then sum=1.0 end
  return clamp01(
    (WR*clamp01(R)+
     WG*clamp01(G)+
     WB*clamp01(B)+
     WE*clamp01(E)+
     WA*clamp01(A))/sum
  )
end

local function missileJamabilityFactor(weapon)
  if not weapon then return 0.8 end
  local tn=""
  pcall(function() tn=string.upper(weapon:getTypeName() or "") end)
  if string.find(tn,"AIM%-120D") then return 0.45 end
  if string.find(tn,"AIM%-120C") then return 0.55 end
  if string.find(tn,"AIM%-120") then return 0.60 end
  if string.find(tn,"R%-77") or string.find(tn,"RVV") then return 0.60 end
  if string.find(tn,"SA%-") or string.find(tn,"5V") or string.find(tn,"9M") then return 0.70 end
  return 0.8
end

-- Defensive: simplified seeker band model for missiles (gameplay abstraction).
-- Returns "X" or "S" to feed into existing bandFactor(st, emitterBand).
local function missileBand(weapon)
  if not weapon then return "X" end
  local tn=""
  pcall(function() tn=string.upper(weapon:getTypeName() or "") end)
  -- Most modern ARH missiles: treat as X-band for simplified gameplay.
  if string.find(tn,"AIM%-120") then return "X" end
  if string.find(tn,"R%-77") or string.find(tn,"RVV") then return "X" end
  -- Default to X for stability; extend mappings later if you want.
  return "X"
end

-- NGJ directional/aspect factor.
local function ngjAspectFactor(st, relDeg)
  if relDeg==nil then
    return hasNGJ(st) and 0.85 or 0.80
  end
  relDeg = relDeg % 360
  if not hasNGJ(st) then
    if (relDeg<=45 or relDeg>=315) or (relDeg>=135 and relDeg<=225) then return 0.90 end
    if (relDeg>=60 and relDeg<=120) or (relDeg>=240 and relDeg<=300) then return 0.75 end
    return 0.82
  end
  if (relDeg<=45 or relDeg>=315) then
    return 1.15
  elseif (relDeg>=135 and relDeg<=225) then
    return 1.10
  elseif (relDeg>=60 and relDeg<=120) or (relDeg>=240 and relDeg<=300) then
    return 0.65
  else
    return 0.85
  end
end

-- =========================================================
-- Offensive Plateau Model Helpers (NEW)
-- =========================================================
local function smoothstep(x)
  x = clamp01(x)
  return x * x * (3 - 2 * x)
end

local function offensivePlateauP(st)
  if hasNGJ(st) then
    return 0.90 -- NGJ / ALQ-249
  end
  return 0.70   -- ALQ-99 family
end

local function offensiveRangePlateau(rangeNm, burnNm, maxNm, plateauStartNm, plateauEndNm, plateauP)
  if not rangeNm or not burnNm or not maxNm then return 0 end
  if rangeNm <= burnNm then return 0 end
  if rangeNm >= maxNm then return 0 end
  local p0 = plateauStartNm or 25.0
  local p1 = plateauEndNm or 40.0
  local P  = plateauP or 0.70
  -- If available max range is shorter than plateau end, compress far-side gracefully.
  if maxNm <= p1 then
    p1 = math.max(p0 + 1.0, maxNm - 1.0)
  end
  if rangeNm < p0 then
    local x = (rangeNm - burnNm) / math.max(0.01, (p0 - burnNm))
    return P * smoothstep(x)
  end
  if rangeNm <= p1 then
    return P
  end
  local x = (maxNm - rangeNm) / math.max(0.01, (maxNm - p1))
  return P * smoothstep(x)
end

local function offensiveShapeModifier(st, G, B, A)
  local bandMul = clamp01((B or 0.8) / 1.2)     -- 1.0 when perfectly matched
  local geomMul = clamp01(G or 0.75)            -- 0..1
  local ngjMul  = clamp01((A or 0.85) / 1.15)   -- normalised to NGJ forward max
  -- Small modifier around requested plateau; won't crush the plateau.
  local m = 0.85 + 0.10 * bandMul + 0.05 * geomMul + 0.05 * ngjMul
  return clamp(m, 0.70, 1.05)
end

local function mToNm(m) return m/1852 end
local function dist2D(a,b) local dx=a.x-b.x local dz=a.z-b.z return math.sqrt(dx*dx+dz*dz) end
-- True/world bearing from ownship to target (BRAA bearing component).
-- DCS horizontal world coordinates use +x as north and +z as east:
-- north=000, east=090, south=180, west=270.
-- Do NOT subtract ownship heading: BRAA bearing is a true/world bearing.
local function bearingDeg(fromPt,toPt)
  local dx=(toPt.x or 0)-(fromPt.x or 0) -- north/south component
  local dz=(toPt.z or 0)-(fromPt.z or 0) -- east/west component
  local brg=math.deg(math.atan2(dz,dx))
  return (brg+360)%360
end

local function getHeadingDeg(unit)
  local ok,pos=pcall(function() return unit:getPosition() end)
  if (not ok) or (not pos) or (not pos.x) then return 0 end
  local fwd=pos.x
  local hdg=math.deg(math.atan2(fwd.z,fwd.x))
  return (hdg+360)%360
end

-- Defensive helpers
local function get3DDist(a,b)
  local dx=(a.x or 0)-(b.x or 0)
  local dy=(a.y or 0)-(b.y or 0)
  local dz=(a.z or 0)-(b.z or 0)
  return math.sqrt(dx*dx+dy*dy+dz*dz)
end

local function getClockBearing(ownUnit,tgtPt)
  if not ownUnit or not tgtPt then return "12 o'clock" end
  local okP,ownPt=pcall(function() return ownUnit:getPoint() end)
  if not okP or not ownPt then return "12 o'clock" end
  local brg=bearingDeg(ownPt,tgtPt)
  local hdg=getHeadingDeg(ownUnit)
  local rel=(brg-hdg)%360
  local clock=math.floor((rel+15)/30)
  if clock==0 then clock=12 end
  return tostring(clock).." o'clock"
end

local function spoofMissileExplosion(point)
  if not point then return end
  local pwr=MISSILE_SPOOF_EXPLOSION_POWER or 0
  if pwr<=0 then return end
  if pwr>250 then pwr=250 end -- safety cap: the blast also hits anything near the missile
  pcall(function() trigger.action.explosion(point,pwr) end)
end

local function inSector(ownUnit,tgtPt,dir)
  if not ownUnit or not tgtPt or not dir then return false end
  local okP,ownPt=pcall(function() return ownUnit:getPoint() end)
  if not okP or not ownPt then return false end
  local brg=bearingDeg(ownPt,tgtPt)
  local hdg=getHeadingDeg(ownUnit)
  local rel=(brg-hdg)%360
  dir=tostring(dir)
  if dir=="FORWARD" then return (rel<=60 or rel>=300) end
  if dir=="AFT" then return (rel>=120 and rel<=240) end
  if dir=="RIGHT" then return (rel>=30 and rel<=150) end
  if dir=="LEFT" then return (rel>=210 and rel<=330) end
  return false
end

-- Loadout-driven channel model
-- Electronic attack is allocated per physical station. The table keeps Lua 5.1
-- local/upvalue use bounded; the receiver and effect implementations remain in
-- this single mission file for DCS sandbox deployment.
-- BEGIN JAMMING PROFILE LIBRARY (generated from Growler_JammingProfiles.lua)
local vrJamProfiles=(function()
-- Growler jamming profile library v1, Lua 5.1.
-- Authoring source: embedded in Growler_AEA_Script.lua for sandbox deployment.
-- No DCS calls, require(), filesystem access or global writes belong here.
-- Bands, channels, ECCM tiers and analysis times are GAMEPLAY conventions.
-- They are not measured ALQ-99/249 coverage or DCS RF telemetry.
-- See docs/JAMMING-PROFILES.md for provenance, limitations and the full inventory.
local profiles={
  version=1,
  bands={"VHF_UHF","L_S","C","X","KU"},
  bandLabels={VHF_UHF="VHF/UHF",L_S="L/S",C="C",X="X",KU="KU/HIGH"},
  pods={
    ALQ99_LOW={label="ALQ-99 LOW",bands={"VHF_UHF","L_S"},barrage=2,deception=1},
    ALQ99_HIGH={label="ALQ-99 HIGH",bands={"C","X","KU"},barrage=2,deception=1},
    ALQ249_MID={label="ALQ-249 MID",bands={"L_S","C","X"},barrage=2,deception=2},
  },
  emitters={},aliases={},
  unknown={label="UNKNOWN EMITTER",role="UNKNOWN",band="UNKNOWN",bands={},
    tier=3,analysisSeconds=30,effects=false,reason="UNSUPPORTED PROFILE"},
}

local function radar(typeName,label,role,band,tier,analysisSeconds,composite)
  profiles.emitters[typeName]={typeName=typeName,label=label,role=role,band=band,
    bands={band},tier=tier,analysisSeconds=analysisSeconds,effects=true,
    scope="UNIT",composite=composite==true,validation="PENDING"}
end

local function unsupported(typeName,label,role,reason,composite)
  profiles.emitters[typeName]={typeName=typeName,label=label,role=role,
    band=composite and "COMPOSITE" or "UNKNOWN",bands={},tier=3,
    analysisSeconds=30,effects=false,reason=reason,scope="UNSUPPORTED",
    composite=composite==true,validation="PENDING"}
end

local function alias(typeName,canonical)
  profiles.aliases[typeName]=canonical
  profiles.emitters[typeName]=profiles.emitters[canonical]
end

-- Exact DCS type names from the integrated mission's HARM/ALIC catalog.
-- SEARCH/ACQUISITION/FIRE_CONTROL describe simulation roles, not separate
-- antennas within one DCS unit. Composite ground units use one declared
-- dominant gameplay band; emission suppression affects their whole unit.
radar("1L13 EWR","Box Spring","SURVEILLANCE","VHF_UHF",1,15)
radar("55G6 EWR","Tall Rack","SURVEILLANCE","VHF_UHF",2,30)
radar("Dog Ear radar","Dog Ear","ACQUISITION","L_S",1,15)
radar("S-300PS 64H6E sr","Big Bird","ACQUISITION","L_S",3,30)
radar("S-300PS 40B6MD sr","Clam Shell","ACQUISITION","X",3,30)
radar("S-300PS 40B6M tr","Flap Lid","FIRE_CONTROL","X",3,30)
alias("S-300PS 5H63C 30H6_tr","S-300PS 40B6M tr")
radar("RLS_19J6","Tin Shield","ACQUISITION","L_S",2,30)
alias("S-300PS 40B6MD sr_19J6","RLS_19J6")
radar("SA-11 Buk SR 9S18M1","Snow Drift","ACQUISITION","C",2,30)
radar("SA-11 Buk LN 9A310M1","Fire Dome","FIRE_CONTROL","X",2,30)
radar("Hawk sr","Hawk MPQ-50","ACQUISITION","C",1,15)
radar("Hawk cwar","Hawk MPQ-55","ACQUISITION","X",1,15)
radar("Hawk tr","Hawk MPQ-46","FIRE_CONTROL","X",1,15)
radar("Patriot str","Patriot MPQ-53","MULTIFUNCTION","C",3,30)
radar("NASAMS_Radar_MPQ64F1","Sentinel","MULTIFUNCTION","X",2,30)
radar("p-19 s-125 sr","Flat Face B","ACQUISITION","VHF_UHF",1,15)
radar("snr s-125 tr","Low Blow","FIRE_CONTROL","X",1,15)
radar("SNR_75V","Fan Song","FIRE_CONTROL","C",1,15)
radar("RPC_5N62V","Square Pair","FIRE_CONTROL","C",1,15)
radar("SON_9","SON-9","FIRE_CONTROL","L_S",1,15)
radar("Roland Radar","Roland MPDR-16","ACQUISITION","L_S",1,15)
radar("rapier_fsa_blindfire_radar","Blindfire","FIRE_CONTROL","X",1,15)
radar("HQ-7_STR_SP","HQ-7 Search","ACQUISITION","L_S",1,15)
radar("HQ-7_LN_SP","HQ-7 Fire Control","FIRE_CONTROL","X",1,15)
radar("CHAP_IRISTSLM_STR","IRIS-T SLM","MULTIFUNCTION","C",3,30)

-- Whole-ground-unit approximations, never independent internal radar effects.
radar("Kub 1S91 str","Straight Flush","MULTIFUNCTION","C",1,15,true)
radar("Osa 9A33 ln","Land Roll","MULTIFUNCTION","X",1,15,true)
radar("Tor 9A331","Tor 9A331","MULTIFUNCTION","X",2,30,true)
radar("CHAP_TorM2","Tor-M2","MULTIFUNCTION","X",3,30,true)
radar("CHAP_PantsirS1","Pantsir-S1","MULTIFUNCTION","X",3,30,true)
radar("2S6 Tunguska","Hot Shot","MULTIFUNCTION","X",2,30,true)
radar("Gepard","Gepard Radar","MULTIFUNCTION","KU",1,15,true)
radar("ZSU-23-4 Shilka","Gun Dish","MULTIFUNCTION","KU",1,15,true)
radar("Roland ADS","Roland Domino","MULTIFUNCTION","X",1,15,true)
radar("Vulcan","Vulcan VPS-2","RANGING","KU",1,15)

-- ALIC membership alone does not establish a controllable radar emitter.
unsupported("Strela-10M3","Strela-10","OPTICAL_IR","NO SUPPORTED RADAR EFFECT",false)
unsupported("rapier_fsa_launcher","Rapier FSA","LAUNCHER","NO SUPPORTED RADAR EFFECT",false)

-- A ship can contain many radar functions. Matching one function must not
-- silently suppress every antenna on its hull. Track/identify only for now.
local ships={
  {"ALBATROS","Grisha"},{"BDK-775","Ropucha"},
  {"CHAP_Project22160","Project 22160"},
  {"CHAP_Project22160_TorM2KM","Project 22160 / Tor-M2KM"},
  {"CVN_71","Theodore Roosevelt"},{"CVN_72","Abraham Lincoln"},
  {"CVN_73","George Washington"},{"CVN_75","Harry S. Truman"},
  {"CV_1143_5","Admiral Kuznetsov"},{"KUZNECOW","Admiral Kuznetsov"},
  {"CastleClass_01","Castle Class"},{"LHA_Tarawa","Tarawa"},
  {"La_Combattante_II","La Combattante II"},{"MOLNIYA","Molniya"},
  {"MOSCOW","Moskva"},{"NEUSTRASH","Neustrashimy"},
  {"PERRY","Oliver Hazard Perry"},{"PIOTR","Pyotr Velikiy"},{"REZKY","Rezky"},
  {"Stennis","John C. Stennis"},{"TICONDEROG","Ticonderoga"},
  {"Type_052B","Type 052B"},{"Type_052C","Type 052C"},
  {"Type_054A","Type 054A"},{"Type_071","Type 071"},
  {"USS_Arleigh_Burke_IIa","Arleigh Burke Flight IIa"},{"VINSON","Carl Vinson"},
  {"leander-gun-achilles","Achilles"},{"leander-gun-andromeda","Andromeda"},
  {"leander-gun-ariadne","Ariadne"},{"leander-gun-condell","Condell"},
  {"leander-gun-lynch","Lynch"},
}
for _,entry in ipairs(ships) do
  unsupported(entry[1],entry[2],"NAVAL","COMPOSITE UNIT",true)
end

function profiles.lookup(typeName)
  -- No broad family/substring fallback: an unfamiliar modded radar is unknown.
  if type(typeName)~="string" then return profiles.unknown end
  return profiles.emitters[typeName] or profiles.unknown
end

function profiles.supports(podId,band)
  local pod=type(podId)=="string" and profiles.pods[podId] or nil
  if not pod or type(band)~="string" then return false end
  for _,supported in ipairs(pod.bands) do if supported==band then return true end end
  return false
end

return profiles

end)()
-- END JAMMING PROFILE LIBRARY
local vrJam={barrageMinQuality=3,profiles=vrJamProfiles}
local function loadoutPods(loadout)
  if loadout=="NONE" then return 0 end
  if loadout=="1xALQ99" then return 1 end
  if loadout=="2xALQ99" then return 2 end
  if loadout=="3xALQ99" then return 3 end
  if loadout=="2xALQ249" then return 2 end
  if loadout=="2xALQ249_1xALQ99" then return 3 end
  return 2
end

local function computeAllocation(st)
  if vrJam.ensure then
    vrJam.ensure(st)
    st._pods=#st.jammingPods; st._offPods=0; st._defPods=0; st._offChannels=0
    for _,pod in ipairs(st.jammingPods) do
      pod.capacity=pod.mode=="DECEPTION" and (pod.type=="ALQ249_MID" and 2 or 1) or 2
      if pod.role=="ATTACK" then
        st._offPods=st._offPods+1
        st._offChannels=st._offChannels+pod.capacity
      elseif pod.mode=="DECEPTION" then st._defPods=st._defPods+1 end
    end
    if vrJam.prune then vrJam.prune(st) end
    return
  end
  local pods=loadoutPods(st.loadout)
  local preset=st.jamPreset or "BALANCED"
  local defPods=0
  if preset=="OFFENSIVE" then defPods=0
  elseif preset=="BALANCED" then defPods=(pods>=2) and 1 or 0
  elseif preset=="DEFENSIVE" then defPods=pods
  else preset="BALANCED"; defPods=(pods>=2) and 1 or 0; st.jamPreset=preset end
  st._pods=pods
  st._defPods=clamp(defPods,0,pods)
  st._offPods=pods-st._defPods
end

local function allocTextShort(st) computeAllocation(st) return string.format("OFF %d DEF %d",st._offPods or 0,st._defPods or 0) end
local function allocTextLong(st) computeAllocation(st) return string.format("%s \n OFF %d DEF %d of %d",tostring(st.jamPreset or "BALANCED"),st._offPods or 0,st._defPods or 0,st._pods or 0) end

local AEA={jammers={},trackedMissiles={},targets={},airHold={},airCooldown={},rwrMarkers={}}

local DEFAULTS={
  xmit=false,rwr=false,power="NORM",band="BOTH",
  maxTargets=6,dir="AUTO",messages="NORM",loadout="2xALQ99",targetingMode="AUTO",
  jamPreset="BALANCED",defDir=nil,displayMode="COMPACT",rwrMode="NORMAL",
}

local function msgToUnit(unit,text,seconds)
  if not unit then return end
  pcall(function() if unit:isExist() then trigger.action.outTextForUnit(unit:getID(),text,seconds or 5) end end)
end

local function unitKey(u)
  if not u then return "nil" end
  local ok,id=pcall(function() return u:getID() end)
  if ok and id then return tostring(id) end
  local ok2,name=pcall(function() return u:getName() end)
  if ok2 and name then return tostring(name) end
  return tostring(u)
end

-- Status / UI
-- Offensive capacity is channel-driven only.
-- 1 OFF pod/channel = 1 radar unit, including a ship as one unit.
local function effMaxTargets(st)
  computeAllocation(st)
  return math.max(0,st._offChannels or st._offPods or 0)
end

local function dirShort(st)
  local d=st.dir
  if d=="AUTO" then
    local a=st._autoDir or "FORWARD"
    if a=="FORWARD" then return "AUTO FWD" end
    if a=="LEFT" then return "AUTO L" end
    if a=="RIGHT" then return "AUTO R" end
    if a=="AFT" then return "AUTO AFT" end
    return "AUTO"
  end
  if d=="FORWARD" then return "FWD" end
  if d=="LEFT" then return "L" end
  if d=="RIGHT" then return "R" end
  if d=="AFT" then return "AFT" end
  return tostring(d or "AUTO")
end

local function compactHeader(st)
  local used=st.usedTargets or 0
  local cap=effMaxTargets(st)
  return string.format("[AEA] XMIT \n TGT %d/%d \n %s \n %s",used,cap,allocTextShort(st),tostring(st.loadout or "?"))
end

local function fullHeader(st)
  local used=st.usedTargets or 0
  local cap=effMaxTargets(st)
  return string.format("[AEA] XMIT PWR %s BAND %s DIR %s MODE %s \n TGT %d/%d \n PRESET %s \n LOAD %s \n %s",
    tostring(st.power),tostring(st.band),dirShort(st),tostring(st.targetingMode or "AUTO"),
    used,cap,tostring(st.jamPreset or "BALANCED"),tostring(st.loadout or "?"),allocTextShort(st))
end

local function buildSamBlock(st,maxLines)
  if not st.jammedSams or #st.jammedSams==0 then return "" end
  local n=math.min(maxLines or 8,#st.jammedSams)
  local out={}
  for i=1,n do out[#out+1]=st.jammedSams[i] end
  return table.concat(out,"\n")
end

local function statusText(st,mode)
  mode=mode or (st.displayMode or "COMPACT")
  if not st.xmit then return "[AEA] OFF" end
  local header=(mode=="FULL") and fullHeader(st) or compactHeader(st)
  local samMax=(mode=="FULL") and FULL_SAM_LINES_MAX or COMPACT_SAM_LINES_MAX
  local samBlock=buildSamBlock(st,samMax)
  if samBlock~="" then return header.."\n"..samBlock end
  return header
end

local function pushStatus(st,unit,forceHeader)
  if not st.xmit then return end
  if not unit or not unit:isExist() then return end
  msgToUnit(unit,statusText(st,st.displayMode or "COMPACT",forceHeader==true),5)
end

local function heartbeat(st,unit)
  if st.messages~="LOW" then return end
  if st.xmit then msgToUnit(unit,"[AEA] STATUS - "..compactHeader(st),4)
  else msgToUnit(unit,"[AEA] STATUS - OFF",3) end
end

local LOADOUTS={
  ["1xALQ99"]={eff=0.85,heat=1.10},["2xALQ99"]={eff=1.00,heat=1.00},["3xALQ99"]={eff=1.10,heat=1.15},
  ["2xALQ249"]={eff=1.15,heat=0.90},["2xALQ249_1xALQ99"]={eff=1.20,heat=1.00},
}

local function powerMods(power)
  if power=="LOW" then return {holdMul=0.75,intervalMul=1.25,resistAdd=0.10,rangeMul=0.90} end
  if power=="HIGH" then return {holdMul=1.25,intervalMul=0.80,resistAdd=-0.10,rangeMul=1.10} end
  return {holdMul=1.00,intervalMul=1.00,resistAdd=0.00,rangeMul=1.00}
end

local function altitudeMul(altM)
  if altM<1500 then return 0.75 elseif altM<6000 then return 1.00 else return 1.20 end
end

local TIER={
  [0]={holdMin=6,holdMax=10,interval=5,resist=0.10},
  [1]={holdMin=4,holdMax=7,interval=4,resist=0.20},
  [2]={holdMin=2,holdMax=5,interval=3,resist=0.35},
  [3]={holdMin=1,holdMax=3,interval=2,resist=0.50},
}

local function getEccmTierForUnit(u)
  local tn=""
  pcall(function() tn=u:getTypeName() or "" end)
  tn=string.lower(tn)
  if string.find(tn,"s-300") or string.find(tn,"sa-10") or string.find(tn,"sa10") or string.find(tn,"sa-20") or string.find(tn,"sa20") or string.find(tn,"sa-21") or string.find(tn,"sa21") or string.find(tn,"patriot") or string.find(tn,"s-400") then return 3 end
  if string.find(tn,"buk") or string.find(tn,"sa-11") or string.find(tn,"sa11") or string.find(tn,"sa-17") or string.find(tn,"sa17") or string.find(tn,"sa-15") or string.find(tn,"tor") then return 2 end
  if string.find(tn,"kub") or string.find(tn,"sa-6") or string.find(tn,"sa6") or string.find(tn,"osa") or string.find(tn,"sa-8") or string.find(tn,"sa8") or string.find(tn,"hawk") then return 1 end
  return 1
end

local function burnThroughNmForTier(tier)
  if tier==3 then return 18 end
  if tier==2 then return 15 end
  if tier==1 then return 12 end
  return 30*RANGE_MULTIPLIER
end

local function maxJamRangeNm(jammerAltM,loadEff,power)
  local pm=powerMods(power)
  local base=70
  return (base*altitudeMul(jammerAltM)*loadEff*pm.rangeMul)*RANGE_MULTIPLIER
end

local function safeHasAttribute(u,attr)
  local ok,res=pcall(function() return u:hasAttribute(attr) end)
  return ok and res
end

local function unitIsEmitter(u)
  if not u then return false end
  local exists,live=pcall(function() return u:isExist() end)
  if not exists or not live then return false end
  local okG,grp=pcall(function() return u:getGroup() end)
  if okG and grp then
    local okC,cat=pcall(function() return grp:getCategory() end)
    if okC and cat==Group.Category.SHIP then return true end
  end
  if safeHasAttribute(u,"EWR") or safeHasAttribute(u,"SAM SR") or safeHasAttribute(u,"SAM TR") or safeHasAttribute(u,"SAM STR") then return true end
  return false
end

local function classifyBand(u)
  if safeHasAttribute(u,"SAM SR") then return "S" end
  if safeHasAttribute(u,"SAM TR") or safeHasAttribute(u,"SAM STR") then return "X" end
  return "X"
end

-- Emitters are scanned for ONE coalition only (the jammer's enemy).
local function enemySideOf(unit)
  local ok,c=pcall(function() return unit:getCoalition() end)
  if not ok then return nil end
  if c==coalition.side.BLUE then return coalition.side.RED end
  if c==coalition.side.RED then return coalition.side.BLUE end
  return nil
end

local _emitCache={}
local function scanEmitters(side)
  if not side then return {} end
  local now=timer.getTime()
  local c=_emitCache[side]
  if c and (now-c.t)<EMITTER_CACHE_SEC then return c.list end
  local emitters={}
  local function scanCat(cat)
    local ok,groups=pcall(function() return coalition.getGroups(side,cat) end)
    if not ok or not groups then return end
    for _,g in ipairs(groups) do
      local okU,units=pcall(function() return g:getUnits() end)
      if okU and units then
        for _,u in ipairs(units) do
          if u and unitIsEmitter(u) then
            emitters[#emitters+1]=u
            if #emitters>=MAX_EMITTERS_CONSIDERED then return end
          end
        end
      end
      if #emitters>=MAX_EMITTERS_CONSIDERED then return end
    end
  end
  scanCat(Group.Category.GROUND)
  if #emitters<MAX_EMITTERS_CONSIDERED then scanCat(Group.Category.SHIP) end
  _emitCache[side]={t=now,list=emitters}
  return emitters
end

-- RWR
local RWR_TICK_SEC=6.0
local RWR_MAX_CONTACTS=10
local RWR_MARKER_REFRESH_SEC=5.0
local RWR_MARKER_TTL_SEC=120.0
local RWR_MARKER_PREFIX="[RWR] "
local RWR_STALE_MARKER_PREFIX="[RWR-STALE] "

local function rwrMarkerIdForKey(key)
  local h=0
  key=tostring(key or "")
  for i=1,#key do h=(h*31 + string.byte(key,i)) % 1900000000 end
  return 900000000 + h
end
local function clearRwrMarker(groupName)
  if not groupName then return end
  local key=tostring(groupName)
  local mk=AEA.rwrMarkers[key]
  if not mk then return end
  pcall(function() trigger.action.removeMark(mk.id) end)
  AEA.rwrMarkers[key]=nil
end
local function markerLabel(groupName, stale)
  if stale then return (RWR_STALE_MARKER_PREFIX or "[RWR-STALE] ")..tostring(groupName or "UNKNOWN") end
  return (RWR_MARKER_PREFIX or "[RWR] ")..tostring(groupName or "UNKNOWN")
end
local function updateRwrMarker(groupName, point, now, sticky, coal)
  if not groupName or not point then return end
  local key=tostring(groupName)
  local id=rwrMarkerIdForKey(key)
  local mk=AEA.rwrMarkers[key]
  if mk and now < (mk.nextRefresh or 0) then
    mk.lastSeen=now
    mk.point=point
    mk.sticky=(sticky==true)
    if mk.stale then mk.stale=false end
    return
  end
  pcall(function() trigger.action.markToCoalition(id, markerLabel(groupName,false), point, coal, true) end)
  if mk then
    mk.lastSeen=now
    mk.nextRefresh=now+(RWR_MARKER_REFRESH_SEC or 5.0)
    mk.point=point
    mk.sticky=(sticky==true)
    mk.stale=false
    mk.groupName=groupName
    mk.coal=coal
  else
    AEA.rwrMarkers[key]={coal=coal,id=id,lastSeen=now,nextRefresh=now+(RWR_MARKER_REFRESH_SEC or 5.0),point=point,sticky=(sticky==true),stale=false,groupName=groupName}
  end
end
local function cleanupRwrMarkers(now)
  for key,mk in pairs(AEA.rwrMarkers) do
    if not mk then
      AEA.rwrMarkers[key]=nil
    else
      local expired = now >= ((mk.lastSeen or 0) + (RWR_MARKER_TTL_SEC or 120.0))
      if expired then
        if mk.sticky then
          if not mk.stale then
            pcall(function() trigger.action.markToCoalition(mk.id, markerLabel(mk.groupName or key, true), mk.point, mk.coal, true) end)
            mk.stale=true
          end
        else
          pcall(function() if mk and mk.id then trigger.action.removeMark(mk.id) end end)
          AEA.rwrMarkers[key]=nil
        end
      end
    end
  end
end
local function rwrClassify(unit)
  if not unit then return "UKN",70,40 end
  local typeName="" local cat=nil
  pcall(function() local d=unit:getDesc() typeName=d and d.typeName or "" cat=d and d.category or nil end)
  local tn=string.upper(typeName or "")
  if cat=="SHIP" or cat==3 then return "SHIP",140,90 end
  if string.find(tn,"S%-400") or string.find(tn,"SA%-21") then return "SA-21",160,105 end
  if string.find(tn,"S%-300") or string.find(tn,"SA%-10") then return "SA-10",140,85 end
  if string.find(tn,"BUK") or string.find(tn,"SA%-11") or string.find(tn,"SA%-17") then return "BUK",120,75 end
  if string.find(tn,"KUB") or string.find(tn,"SA%-6") then return "SA-6",90,55 end
  if string.find(tn,"OSA") or string.find(tn,"SA%-8") then return "SA-8",55,30 end
  if string.find(tn,"TOR") or string.find(tn,"SA%-15") then return "SA-15",60,35 end
  if string.find(tn,"HAWK") then return "HAWK",80,50 end
  if string.find(tn,"PATRIOT") then return "PATRIOT",140,90 end
  local ok,d=pcall(function() return unit:getDesc() end)
  if ok and d and d.attributes then
    local a=d.attributes
    if a["EWR"] then return "EWR",160,110 end
    if a["SAM SR"] then return "SAM",110,65 end
    if a["SAM TR"] or a["SAM STR"] then return "SAM",90,55 end
  end
  return "UKN",70,40
end

local function rwrLineForUnit(st,ownPt,u)
  local okP,tgtPt=pcall(function() return u:getPoint() end)
  if not okP or not tgtPt then return nil,nil end
  local rngNm=mToNm(dist2D(ownPt,tgtPt))
  local name,det,id=rwrClassify(u)
  local altFt=(ownPt.y or 0)*3.28084
  local altMult=1.0+math.min(0.25,math.max(0.0,(altFt-5000)/60000))
  det=det*altMult
  if rngNm>det then return nil,nil end
  local brg=bearingDeg(ownPt,tgtPt)
  local show="UKN"
  if rngNm<=id*altMult then show=name end
  return string.format("[AEA] RWR: %s %03dÃƒÆ’Ã¢â‚¬Å¡Ãƒâ€šÃ‚Â° %.0fnm",show,math.floor(brg+0.5),rngNm),rngNm
end

local function runRWR(now,unit,st)
  if not st.rwr then return end
  if not unit or not unit:isExist() then return end
  local interval=RWR_TICK_SEC
  if st.messages=="LOW" then interval=HEARTBEAT_SEC end
  if now<(st.nextRwrTick or 0) then return end
  st.nextRwrTick=now+interval
  local ownPt=unit:getPoint()
  local emitters=scanEmitters(enemySideOf(unit))
  local byGroup={}
  for _,e in ipairs(emitters) do
    if e and e:isExist() then
      local activeOk,isAct=pcall(function() return e:isActive() end)
      if not (activeOk and (not isAct)) then
        local gName="UNK_GROUP"
        pcall(function() local g=e:getGroup() if g and g:isExist() then gName=g:getName() end end)
        local line,rng=rwrLineForUnit(st,ownPt,e)
        if line and rng then
          local okPt,tgtPt=pcall(function() return e:getPoint() end)
          if okPt and tgtPt then updateRwrMarker(gName,tgtPt,now,(st.rwrMode=="STICKY"),unit:getCoalition()) end
          local cur=byGroup[gName]
          if (not cur) or (rng<cur.rng) then byGroup[gName]={line=line,rng=rng} end
        end
      end
    end
  end
  local contacts={}
  for _,v in pairs(byGroup) do contacts[#contacts+1]=v end
  if #contacts==0 then st.rwrLastMsg="" cleanupRwrMarkers(now) return end
  table.sort(contacts,function(a,b) return a.rng<b.rng end)
  local n=math.min(RWR_MAX_CONTACTS or 10,#contacts)
  for i=1,n do
    local msg=contacts[i].line
    msg=string.gsub(msg,"%[AEA%] RWR:",string.format("[AEA] RWR C%d:",i))
    msgToUnit(unit,msg,5)
  end
  st.rwrLastMsg=contacts[1].line
  cleanupRwrMarkers(now)
end

-- =========================================================
-- RADAR EFFECT LAYER
-- One state per radar unit incarnation. Never change ground/naval group options.
-- Holds share one owner so another pilot cannot restore a radar prematurely.
-- =========================================================
local function safeExists(o)
  if not o then return false end
  local ok,r=pcall(function() return o:isExist() end)
  return ok and r==true
end

local function groupByName(gname)
  if not gname then return nil end
  local ok,g=pcall(function() return Group.getByName(gname) end)
  if ok and g and safeExists(g) then return g end
  return nil
end

local function groupIsShip(g)
  local ok,r=pcall(function() return g:getCategory()==Group.Category.SHIP end)
  return ok and r==true
end

-- AI aircraft ROE (group level). Restore to WEAPON_FREE (air default), NOT OPEN_FIRE.
local function setAirGroupHold(gname,hold)
  local g=groupByName(gname)
  if not g then return false end
  local ok=pcall(function()
    local O=AI.Option.Air
    g:getController():setOption(O.id.ROE,hold and O.val.ROE.WEAPON_HOLD or O.val.ROE.WEAPON_FREE)
  end)
  return ok
end

-- Per-tier radar emission hold and reacquisition window.
local JAM_CYCLE={
  [0]={holdMin=14,holdMax=22,windowMin=2, windowMax=3},
  [1]={holdMin=12,holdMax=18,windowMin=3, windowMax=5},
  [2]={holdMin=9, holdMax=14,windowMin=5, windowMax=8},
  [3]={holdMin=7, holdMax=11,windowMin=8, windowMax=12},
}
-- Window after a failed radar jam roll.
local JAM_RETRY={[0]={4,6},[1]={4,6},[2]={6,9},[3]={7,10}}

local function radarIdentity(unit)
  if not safeExists(unit) then return nil end
  local ok,name,id=pcall(function() return unit:getName(),unit:getID() end)
  if ok and type(name)=="string" and name~="" and id~=nil then return name,tostring(id) end
end

local function currentRadar(ts)
  local ok,unit=pcall(function() return Unit.getByName(ts.name) end)
  if not ok or not safeExists(ts.unit) then return nil end
  local name,id=radarIdentity(unit)
  if name==ts.name and id==ts.id then return unit end
end

local function targetState(unit)
  local name,id=radarIdentity(unit)
  if not name then return nil end
  local ts=AEA.targets[name]
  if not ts or ts.id~=id or not safeExists(ts.unit) then
    ts={name=name,id=id,unit=unit,state="OPEN",jamUntil=0,windowUntil=0,tier=1}
    AEA.targets[name]=ts
  end
  return ts
end

local function radarAvailable(unit)
  if not safeExists(unit) then return false end
  local ok,active,emitting=pcall(function() return unit:isActive(),unit:getRadar() end)
  if not ok or not active then return false end
  local name,id=radarIdentity(unit)
  local ts=name and AEA.targets[name]
  -- Keep our own dark radar selectable and in the scoring scan until release.
  return emitting==true or (ts and ts.id==id and ts.ownsEmission and currentRadar(ts)~=nil) or false
end

local function radarEmission(ts,enabled)
  local unit=currentRadar(ts)
  if not unit then return "gone" end
  local ok,result=pcall(function() return unit:enableEmission(enabled) end)
  if ok and result~=false then return "accepted" end
  -- One warning per transition; retries are bounded by the service cadence.
  if not ts.commandFailed and env and env.warning then
    env.warning("[GrowlerAEA] Radar emission command failed: "..ts.name)
  end
  ts.commandFailed=true
  return "failed"
end

local function applyJam(ts,now,holdSec,jammerName)
  if radarEmission(ts,false)~="accepted" then return false end
  ts.commandFailed=nil
  ts.ownsEmission=true
  ts.state="JAMMED"
  ts.jamUntil=now+holdSec
  ts.jammer=jammerName
  local jammer=Unit.getByName(jammerName)
  ts.jammerUnit=jammer
  ts.jammerId=jammer and tostring(jammer:getID())
  ts.pilot=jammer and jammer:getPlayerName()
  return true
end

local function releaseJam(ts,now,windowSec)
  if ts.ownsEmission then
    if radarEmission(ts,true)=="failed" then
      ts.state="RELEASING"
      ts.releaseWindow=windowSec
      return false
    end
    ts.ownsEmission=nil
  end
  ts.commandFailed=nil
  ts.jammer=nil
  ts.jammerUnit=nil
  ts.releaseWindow=nil
  if windowSec and windowSec>0 then
    ts.state="WINDOW"
    ts.windowUntil=now+windowSec
  else
    ts.state="OPEN"
  end
  return true
end

-- Release this jammer's radars that lost their channel or eligibility.
local function releaseOwnedExcept(uname,keep,now)
  for _,ts in pairs(AEA.targets) do
    if ts.ownsEmission and ts.jammer==uname and not (keep and keep[ts.name]) then
      releaseJam(ts,now,0)
    end
  end
end

local function serviceTargets(now)
  for name,ts in pairs(AEA.targets) do
    local radar=currentRadar(ts)
    if not radar then
      -- Never enable a replacement that reused the old mission unit name.
      AEA.targets[name]=nil
    elseif ts.state=="RELEASING" then
      releaseJam(ts,now,ts.releaseWindow)
    elseif ts.state=="JAMMED" then
      local jst=ts.jammer and AEA.jammers[ts.jammer] or nil
      local ok,valid=pcall(function()
        local ju=Unit.getByName(ts.jammer)
        return jst and jst.xmit and safeExists(ts.jammerUnit) and safeExists(ju)
          and tostring(ju:getID())==ts.jammerId and ju:getPlayerName()==ts.pilot
          and ts.pilot~=nil and ju:getCoalition()~=radar:getCoalition() and radar:isActive()
      end)
      if not ok or not valid then
        releaseJam(ts,now,0)
      elseif now>=ts.jamUntil then
        local c=JAM_CYCLE[ts.tier or 1] or JAM_CYCLE[1]
        local pm=powerMods(ts.effectPower or jst.power)
        local window=ts.effectMode=="DECEPTION" and randf(4,6) or randf(c.windowMin,c.windowMax)/math.max(0.5,pm.holdMul)
        releaseJam(ts,now,window)
      end
    elseif (ts.state=="WINDOW" or ts.state=="UNAVAILABLE") and now>=ts.windowUntil then
      ts.state="OPEN"
    end
    -- Unowned OPEN states are cheap to recreate; do not retain dead scan history.
    if ts.state=="OPEN" then AEA.targets[name]=nil end
  end
  for gname,rec in pairs(AEA.airHold) do
    if now>=rec.untilT then
      setAirGroupHold(gname,false)
      AEA.airHold[gname]=nil
    end
  end
end

local function jammedSamLine(now,jammerUnit,t,ts)
  local u=t.unit
  if not safeExists(u) then return nil end
  local okJp,jp=pcall(function() return jammerUnit:getPoint() end)
  local okTp,tp=pcall(function() return u:getPoint() end)
  if not okJp or not okTp or not jp or not tp then return nil end
  local brg=bearingDeg(jp,tp)
  local rngNm=t.rangeNm or mToNm(dist2D(jp,tp))
  local name=t.targetName or u:getName()
  local state=""
  if ts and ts.state=="JAMMED" then
    local ok,emitting=pcall(function() return u:getRadar() end)
    state=ok and emitting==false and string.format("JAMMED %.0fs",math.max(0,ts.jamUntil-now)) or "SUPPRESSING"
  elseif ts and ts.state=="UNAVAILABLE" then state="UNAVAILABLE"
  elseif ts and ts.state=="RELEASING" then state="RESTORE PENDING"
  elseif ts and ts.state=="WINDOW" then state=string.format("REACQ %.0fs",math.max(0,ts.windowUntil-now)) end
  if state=="" and rngNm<=burnThroughNmForTier(t.tier or 1) then state="BURNTHROUGH" end
  if state~="" then return string.format("%s %03dÃƒÆ’Ã¢â‚¬Å¡Ãƒâ€šÃ‚Â° %.0fnm %s",name,math.floor(brg+0.5),rngNm,state) end
  return string.format("%s %03dÃƒÆ’Ã¢â‚¬Å¡Ãƒâ€šÃ‚Â° %.0fnm",name,math.floor(brg+0.5),rngNm)
end

-- Terrain line-of-sight between jammer and emitter antenna.
local function hasLOS(jp,ep)
  if not REQUIRE_LOS then return true end
  local ok,vis=pcall(function()
    return land.isVisible({x=jp.x,y=jp.y,z=jp.z},{x=ep.x,y=(ep.y or 0)+LOS_EMITTER_OFFSET_M,z=ep.z})
  end)
  if not ok then return false end
  return vis==true
end

-- OFFENSIVE pJam for one emitter at one range (plateau model + shape + power).
local function offensivePjam(jammerUnit,st,emitter,rangeNm,tier,jp,ep)
  local burn=burnThroughNmForTier(tier)
  local loadEff=(LOADOUTS[st.loadout] or {eff=1.0}).eff
  local maxR=maxJamRangeNm(jp.y or 0,loadEff,st.power)
  local rel=(bearingDeg(jp,ep)-getHeadingDeg(jammerUnit))%360
  local G=geometryFactor(rel)*dirAlignFactor(st,rel)
  local B=bandFactor(st,classifyBand(emitter))
  local A=ngjAspectFactor(st,rel)
  local pRange=offensiveRangePlateau(rangeNm,burn,maxR,25.0,40.0,offensivePlateauP(st))
  local p=clamp01(pRange*offensiveShapeModifier(st,G,B,A))
  if st.power=="LOW" then p=p*0.90 elseif st.power=="HIGH" then p=p*1.10 end
  return clamp01(p)
end

-- Used by AUTO ranking, manual menu and runJamming. score == pJam (0 inside burn-through).
local function scoreEmitter(jammerUnit,st,emitter)
  local jp=jammerUnit:getPoint()
  local ep=emitter:getPoint()
  local rangeNm=mToNm(dist2D(jp,ep))
  local tier=getEccmTierForUnit(emitter)
  local burn=burnThroughNmForTier(tier)
  local maxR=100
  if rangeNm>maxR then return nil end
  if not hasLOS(jp,ep) then return nil end
  if rangeNm<=burn then return {unit=emitter,score=0,rangeNm=rangeNm,tier=tier} end
  return {unit=emitter,score=offensivePjam(jammerUnit,st,emitter,rangeNm,tier,jp,ep),rangeNm=rangeNm,tier=tier}
end

-- Manual targeting
local function ensureManualTargetState(st) if not st.manualTargets then st.manualTargets={} end if not st.manualOrder then st.manualOrder={} end end

local function manualSelectedCount(st)
  ensureManualTargetState(st)
  local n=0
  for _,targetName in ipairs(st.manualOrder) do if st.manualTargets[targetName] then n=n+1 end end
  return n
end

local function manualRemoveTarget(st,targetName)
  ensureManualTargetState(st)
  st.manualTargets[targetName]=nil
  for _,pod in ipairs(st.jammingPods or {}) do
    for slot,pick in pairs(pod.picks or {}) do if pick and pick.name==targetName then pod.picks[slot]=false end end
  end
  local newOrder={}
  for _,name in ipairs(st.manualOrder) do if name~=targetName and st.manualTargets[name] then newOrder[#newOrder+1]=name end end
  st.manualOrder=newOrder
end

local function manualClearTargets(st)
  st.manualTargets={} st.manualOrder={}
  for _,pod in ipairs(st.jammingPods or {}) do pod.picks={}; pod.slots={} end
end

local function manualAddTarget(st,targetName)
  ensureManualTargetState(st)
  if st.manualTargets[targetName] then return true end

  -- Capacity follows OFF channels only
  local maxT=effMaxTargets(st)
  if manualSelectedCount(st)>=maxT then return false end
  st.manualTargets[targetName]=true
  st.manualOrder[#st.manualOrder+1]=targetName
  return true
end

local function manualToggleTarget(unit,st,targetName)
  ensureManualTargetState(st)
  if st.manualTargets[targetName] then
    manualRemoveTarget(st,targetName)
    msgToUnit(unit,"[AEA] MANUAL TARGET REMOVED: "..targetName,4)
  else
    local ok=manualAddTarget(st,targetName)
    if ok then
      for _,pod in ipairs(st.jammingPods or {}) do
        for i=1,2 do if pod.picks and pod.picks[i]==false then pod.picks[i]=nil end end
      end
    end
    if ok then msgToUnit(unit,"[AEA] MANUAL TARGET ADDED: "..targetName,4)
    else msgToUnit(unit,string.format("[AEA] MANUAL TARGET LIST FULL (%d)",effMaxTargets(st)),4) end
  end
  st.nextManualMenuRefresh=0
end

local function emitterTargetMapForJammer(jammerUnit,st)
  local targets={}
  for _,emitter in ipairs(scanEmitters(enemySideOf(jammerUnit))) do
    if radarAvailable(emitter) and emitter:getCoalition()==enemySideOf(jammerUnit) then
      local name=radarIdentity(emitter)
      local score=scoreEmitter(jammerUnit,st,emitter)
      if name and score then
        targets[name]={targetName=name,units={emitter},bestScore=score.score,bestUnit=emitter,
          minRangeNm=score.rangeNm,tier=score.tier}
      end
    end
  end
  return targets
end

-- Assigned by the shared emitter-label catalog before any scheduled menu tick.
local vrRadarLabel
local function sortedTargetsForMenu(groupMap,st)
  ensureManualTargetState(st)
  local out={}
  for _,gm in pairs(groupMap) do out[#out+1]={targetName=gm.targetName,rangeNm=gm.minRangeNm or 9999,selected=st.manualTargets[gm.targetName]==true} end
  table.sort(out,function(a,b) if a.selected~=b.selected then return a.selected end if a.rangeNm~=b.rangeNm then return a.rangeNm<b.rangeNm end return tostring(a.targetName)<tostring(b.targetName) end)
  return out
end

local function rebuildManualTargetMenu(unit,st)
  if not unit or not unit:isExist() then return end
  if not st.targetingRootMenu then return end
  ensureManualTargetState(st)
  local gid=unit:getGroup():getID()
  if st.manualTargetsMenu then pcall(function() missionCommands.removeItemForGroup(gid,st.manualTargetsMenu) end) st.manualTargetsMenu=nil end
  local selected=manualSelectedCount(st)
  st.manualTargetsMenu=missionCommands.addSubMenuForGroup(gid,string.format("MANUAL TARGETS (%d/%d)",selected,effMaxTargets(st)),st.targetingRootMenu)
  missionCommands.addCommandForGroup(gid,"CLEAR SELECTED TARGETS",st.manualTargetsMenu,function()
    manualClearTargets(st) msgToUnit(unit,"[AEA] MANUAL TARGETS CLEARED",4) st.nextManualMenuRefresh=0 pushStatus(st,unit,true)
  end)
  if vrJam.addChannelMenus then vrJam.addChannelMenus(unit,st,st.manualTargetsMenu) end
  local groupMap=emitterTargetMapForJammer(unit,st)
  local list=sortedTargetsForMenu(groupMap,st)
  local shown=0
  for _,item in ipairs(list) do
    if shown>=MANUAL_MENU_MAX_ITEMS then break end
    local targetNameForCmd=item.targetName
    local mark=item.selected and "[X]" or "[ ]"
    local emitter=groupMap[targetNameForCmd].bestUnit
    local label=string.format("%02d %s %03.0fnm %s",shown+1,mark,item.rangeNm or 0,vrRadarLabel(emitter))
    missionCommands.addCommandForGroup(gid,label,st.manualTargetsMenu,function()
      if st.manualTargets[targetNameForCmd] or emitterTargetMapForJammer(unit,st)[targetNameForCmd] then
        manualToggleTarget(unit,st,targetNameForCmd) pushStatus(st,unit,true)
      end
    end)
    shown=shown+1
  end
end

local function updateManualTargetMenu(now,unit,st)
  if not st.targetingRootMenu then return end
  if now<(st.nextManualMenuRefresh or 0) then return end
  st.nextManualMenuRefresh=now+MANUAL_MENU_REFRESH_SEC
  rebuildManualTargetMenu(unit,st)
end

-- =========================================================
-- OFFENSIVE JAMMING
-- 1 OFF channel = 1 selected radar. Its own band, geometry and tier drive the roll.
-- DCS decides how emission loss affects tracking and missiles. No group-wide
-- missile deletion: the launcher's group does not identify its guiding radar.
-- =========================================================
local function engageRadar(now,jammerUnit,st,t)
  local ts=targetState(t.unit)
  if not ts then return nil end
  ts.tier=t.tier or ts.tier or 1
  local burn=burnThroughNmForTier(ts.tier)
  local rng=t.rangeNm or 9999

  if ts.state=="JAMMED" then
    -- Our own hold: burn-through releases this radar immediately.
    if ts.jammer==st.unitName and rng<=burn then releaseJam(ts,now,4) end
    return ts
  end
  if ts.state~="OPEN" then return ts end
  if rng<=burn then return ts end             -- hard burn-through: no jam attempt

  local pJam=clamp01(t.score or 0)
  if _rand()<pJam then
    local c=JAM_CYCLE[ts.tier] or JAM_CYCLE[1]
    local pod=t.pod
    local deception=pod and pod.mode=="DECEPTION"
    local pm=powerMods(pod and pod.power or st.power)
    local hold=deception and (pod.type=="ALQ249_MID" and randf(28,40) or randf(14,22)) or randf(c.holdMin,c.holdMax)*pm.holdMul
    ts.effectMode=deception and "DECEPTION" or "BARRAGE"; ts.effectPower=pod and pod.power or st.power
    ts.podId=pod and pod.id; ts.trackId=t.trackId; ts.trackQuality=t.trackQuality
    if not applyJam(ts,now,hold,st.unitName) then
      ts.state="UNAVAILABLE"
      ts.windowUntil=now+5
    end
  else
    local r=JAM_RETRY[ts.tier] or JAM_RETRY[1]
    local a,b=r[1],r[2]
    local g=t.unit:getGroup()
    if g and groupIsShip(g) then a,b=a+1,b+2 end
    ts.state="WINDOW"
    ts.windowUntil=now+randf(a,b)
  end
  return ts
end

local function runJamming(now,jammerUnit,st)
  vrJam.run(now,jammerUnit,st)
end

-- =========================================================
-- MISSILE TRACKING + DEFENSIVE SPOOF (v2.0)
-- * Only ENEMY-coalition, radar-guided MISSILES are tracked (not bombs/shells/IR).
-- * Only missiles aimed at the jammer (or its flight) are engaged.
-- * Each DEF pod is a channel slot: 1 missile per slot per cooldown, extra missiles saturate.
-- * ONE decision per missile per jammer: when it enters the envelope the outcome and the
--   defeat range are rolled once. No per-tick re-rolling (that made kills ~guaranteed).
-- =========================================================
local function isRadarGuided(weapon)
  local tn=""
  pcall(function() tn=weapon:getTypeName() or "" end)
  tn=string.upper(tn)
  if string.find(tn,"AIM%-9") or string.find(tn,"R%-73") or string.find(tn,"IR") then return false end
  return true
end

local function isJammableMissile(w)
  local desc=nil
  pcall(function() desc=w:getDesc() end)
  if desc and Weapon and Weapon.Category and desc.category~=nil and desc.category~=Weapon.Category.MISSILE then
    return false
  end
  local gt=Weapon and Weapon.GuidanceType
  if desc and gt and desc.guidance then
    if desc.guidance==gt.IR or desc.guidance==gt.LASER or desc.guidance==gt.TV or desc.guidance==gt.RADAR_PASSIVE then return false end
    if desc.guidance==gt.RADAR_ACTIVE or desc.guidance==gt.RADAR_SEMI_ACTIVE then return true end
  end
  return isRadarGuided(w)
end

local function missileLaunchWarningRelevant(weapon,weaponCoal)
  if not safeExists(weapon) then return end
  local okW,wp=pcall(function() return weapon:getPoint() end)
  if not okW or not wp then return end
  for uname,st in pairs(AEA.jammers) do
    if st and st.rwr then
      local u=Unit.getByName(uname)
      if safeExists(u) then
        local okC,uc=pcall(function() return u:getCoalition() end)
        if okC and uc~=weaponCoal then          -- ignore friendly launches
          local jp=u:getPoint()
          local rng=mToNm(dist2D(jp,wp))
          if rng<=MISSILE_WARNING_RANGE_NM then
            msgToUnit(u,string.format("[AEA] MSL LAUNCH - %03dÃƒÆ’Ã¢â‚¬Å¡Ãƒâ€šÃ‚Â° - %.0f NM",bearingDeg(jp,wp),rng),4)
          end
        end
      end
    end
  end
end

local AEA_EventHandler={}
function AEA_EventHandler:onEvent(e)
  if not e or e.id~=world.event.S_EVENT_SHOT then return end
  local w=e.weapon
  if not safeExists(w) then return end
  if not isJammableMissile(w) then return end
  local lg=nil
  local launcher,launcherId
  pcall(function()
    local g=e.initiator:getGroup(); lg=g and g:getName()
    launcher=e.initiator:getName(); launcherId=tostring(e.initiator:getID())
  end)
  local wc=nil
  pcall(function() wc=w:getCoalition() end)
  AEA._seq=(AEA._seq or 0)+1
  AEA.trackedMissiles[AEA._seq]={missile=w,created=timer.getTime(),launcherGroup=lg,launcher=launcher,launcherId=launcherId,coal=wc,def={}}
  missileLaunchWarningRelevant(w,wc)
end
world.addEventHandler(AEA_EventHandler)

-- Is this missile going for the jammer (or its flight)? Returns true / false / nil(unknown)
local function missileAimedAt(m,jammerUnit)
  local okT,tgt=pcall(function() return m:getTarget() end)
  if not okT or not tgt then return nil end
  local res=false
  pcall(function()
    if tgt:getName()==jammerUnit:getName() then res=true return end
    if DEF_PROTECT_FLIGHT then
      local tg=tgt:getGroup() local jg=jammerUnit:getGroup()
      if tg and jg and tg:getName()==jg:getName() then res=true end
    end
  end)
  return res
end

-- Is the missile flying towards the jammer? minCos 0 = merely approaching (target known),
-- 0.7 = must be pointed at us (target unknown). Stops spending a channel on a missile that already passed.
local function missileClosing(m,jp,mp,minCos)
  local ok,v=pcall(function() return m:getVelocity() end)
  if not ok or not v then return true end
  local dx,dy,dz=jp.x-mp.x,jp.y-mp.y,jp.z-mp.z
  local d=math.sqrt(dx*dx+dy*dy+dz*dz)
  local s=math.sqrt(v.x*v.x+v.y*v.y+v.z*v.z)
  if d<1 or s<1 then return true end
  return ((v.x*dx+v.y*dy+v.z*dz)/(d*s))>(minCos or 0.7)
end

local function defEnvelope(st)
  local burnNm=SIMP_JAM.DEF_BURN_NM or 2.0
  local maxNm=SIMP_JAM.DEF_MAX_NM or 8.0
  local cool=SIMP_JAM.DEF_KILL_BASE_SEC or 10.0
  if st.power=="LOW" then maxNm=maxNm*0.85 cool=cool*1.20
  elseif st.power=="HIGH" then maxNm=maxNm*1.15 burnNm=burnNm*1.05 cool=cool*0.85 end
  maxNm=maxNm*(1.0+0.15*math.max(0,(st._defPods or 1)-1))
  return burnNm,maxNm,cool
end

local function takeDefSlot(st,now,cool)
  st._defBusy=st._defBusy or {}
  for i=1,(st._defPods or 0) do
    if now>=(st._defBusy[i] or 0) then st._defBusy[i]=now+cool return i end
  end
  return nil
end

local function runMissileDefense(now,jammerUnit,st)
  vrJam.defend(now,jammerUnit,st)
end

-- =========================================================
-- AI AIRCRAFT EFFECT (v2.0): ENEMY AI flights only, group-level hold fire, restored to WEAPON_FREE.
-- Needs at least one OFF channel. Chance scales with range, power and NGJ.
-- =========================================================
local function runAircraftEffects(now,jammerUnit,st)
  if vrJam.ensure or not AIR_JAM_ENABLED or not st.xmit then return end
  computeAllocation(st)
  if (st._offPods or 0)<=0 then return end
  local enemy=enemySideOf(jammerUnit)
  if not enemy then return end
  local okJ,jp=pcall(function() return jammerUnit:getPoint() end)
  if not okJ or not jp then return end
  local ok,groups=pcall(function() return coalition.getGroups(enemy,Group.Category.AIRPLANE) end)
  if not ok or not groups then return end

  local base=0.10
  if st.power=="LOW" then base=0.07 elseif st.power=="HIGH" then base=0.14 end
  if hasNGJ(st) then base=base*1.20 end
  local pm=powerMods(st.power)
  local events=0

  for _,g in ipairs(groups) do
    local gname=nil
    pcall(function() gname=g:getName() end)
    if gname and not AEA.airHold[gname] and now>=(AEA.airCooldown[gname] or 0) then
      local lead,hasPlayer=nil,false
      local okU,units=pcall(function() return g:getUnits() end)
      if okU and units then
        for _,u in ipairs(units) do
          if safeExists(u) then
            local okN,pn=pcall(function() return u:getPlayerName() end)
            if okN and pn~=nil then hasPlayer=true end
            lead=lead or u
          end
        end
      end
      if lead and not hasPlayer then
        local okP,up=pcall(function() return lead:getPoint() end)
        if okP and up then
          local rngNm=mToNm(dist2D(jp,up))
          if rngNm<=AIR_EFFECT_RANGE_NM then
            local shape=0.5+0.5*rangeFactor(rngNm,1.0,AIR_EFFECT_RANGE_NM)
            if _rand()<clamp01(base*shape) then
              if setAirGroupHold(gname,true) then
                local hold=randf(4.0,8.0)*pm.holdMul
                AEA.airHold[gname]={untilT=now+hold}
                AEA.airCooldown[gname]=now+hold+AIR_EVENT_COOLDOWN
                events=events+1
                if events>=AIR_MAX_EVENTS_PER_TICK then return end
              end
            end
          end
        end
      end
    end
  end
end

-- Heat model
local function updateHeat(now,jammerUnit,st)
  vrJam.heat(now,jammerUnit,st)
end

-- CJS v2.4: FA-18EFG_HARDPOINTS_V2.lua, stations 3/9/6.
local function jammerCombination(n99,n249)
  if n249==0 and n99>=1 and n99<=3 then return n99.."xALQ99" end
  if n249==2 and n99==0 then return "2xALQ249" end
  if n249==2 and n99==1 then return "2xALQ249_1xALQ99" end
  return nil,"No supported CJS pods; select loadout manually"
end

local function liveJammerLoadout(unit)
  local ok,left,right,center=pcall(function()
    return unit:getDrawArgumentValue(1703),
      unit:getDrawArgumentValue(1709),unit:getDrawArgumentValue(1706)
  end)
  if not ok then return nil,nil,false end
  for _,value in ipairs({left,right,center}) do
    if type(value)~="number" or value~=value or value<0 or value>1 then return nil,nil,false end
  end
  if type(left)~="number" or type(right)~="number" or type(center)~="number" then return nil,nil,false end
  local function near(value,wanted) return math.abs(value-wanted)<0.02 end
  local n99,n249=0,0
  for _,value in ipairs({left,right}) do
    if near(value,0.5) then n99=n99+1 elseif near(value,0.95) then n249=n249+1 end
  end
  if near(center,0.85) then n99=n99+1 end
  local detected,reason=jammerCombination(n99,n249)
  return detected,reason,true
end

-- CJS payload CLSIDs are saved in the mission, including pods omitted by getAmmo.
local function detectJammerLoadout(unit)
  local ok,kind=pcall(function() return unit:getTypeName() end)
  if not ok or kind~="EA-18G" then
    return nil,"Select simulated jammer pods manually in CONFIGURE"
  end
  local detected,reason,available=liveJammerLoadout(unit)
  if available then return detected,reason,"LIVE" end
  local name=unit:getName()
  local mission=env and env.mission
  for _,side in pairs(mission and mission.coalition or {}) do
    for _,country in pairs(side.country or {}) do
      for _,group in pairs(country.plane and country.plane.group or {}) do
        for _,entry in pairs(group.units or {}) do
          if entry.name==name then
            local n99,n249=0,0
            for _,pylon in pairs(entry.payload and entry.payload.pylons or {}) do
              local id=tostring(pylon.CLSID or ""):upper()
              if id:match("^%{SUPERHORNET_PYLON_%d+_%u+_AN?ALQ_99_[%u_]+%}$")
                or id:match("^%{SUPERHORNET_PYLON_%d+_%u+_ALQ_99_[%u_]+%}$") then
                n99=n99+1
              elseif id:match("^%{SUPERHORNET_PYLON_%d+_%u+_ALQ_249_[%u_]+%}$") then
                n249=n249+1
              end
            end
            local detected,reason=jammerCombination(n99,n249)
            return detected,reason,"MISSION"
          end
        end
      end
    end
  end
  return nil,"Aircraft payload unavailable; select loadout manually"
end

-- Profiles are embedded below before the mission starts. Never require files
-- from the mission sandbox. Unknown emitters are sensed, but effects-disabled.
function vrJam.manualSpecs(loadout)
  local kinds={}
  if loadout=="1xALQ99" then kinds={{"P3","ALQ99_HIGH"}}
  elseif loadout=="2xALQ99" then kinds={{"P3","ALQ99_HIGH"},{"P9","ALQ99_HIGH"}}
  elseif loadout=="3xALQ99" then kinds={{"P3","ALQ99_HIGH"},{"P6","ALQ99_LOW"},{"P9","ALQ99_HIGH"}}
  elseif loadout=="2xALQ249" then kinds={{"P3","ALQ249_MID"},{"P9","ALQ249_MID"}}
  elseif loadout=="2xALQ249_1xALQ99" then kinds={{"P3","ALQ249_MID"},{"P6","ALQ99_LOW"},{"P9","ALQ249_MID"}} end
  return kinds
end
function vrJam.detect(unit)
  local ok,kind=pcall(function() return unit:getTypeName() end)
  if not ok or kind~="EA-18G" then return nil,"MANUAL" end
  local valid,left,right,center=pcall(function()
    return unit:getDrawArgumentValue(1703),unit:getDrawArgumentValue(1709),unit:getDrawArgumentValue(1706)
  end)
  if valid and type(left)=="number" and type(right)=="number" and type(center)=="number" then
    for _,v in ipairs({left,right,center}) do
      if v~=v or v<0 or v>1 then valid=false end
    end
    if valid then
      local out={}
      for _,entry in ipairs({{"P3",left},{"P9",right}}) do
        if math.abs(entry[2]-.5)<.02 then out[#out+1]={entry[1],"ALQ99_HIGH"}
        elseif math.abs(entry[2]-.95)<.02 then out[#out+1]={entry[1],"ALQ249_MID"} end
      end
      if math.abs(center-.85)<.02 then out[#out+1]={"P6","ALQ99_LOW"} end
      table.sort(out,function(a,b) return a[1]<b[1] end)
      return out,"LIVE"
    end
  end
  for _,side in pairs(env and env.mission and env.mission.coalition or {}) do
    for _,country in pairs(side.country or {}) do
      for _,group in pairs(country.plane and country.plane.group or {}) do
        for _,entry in pairs(group.units or {}) do
          if entry.name==unit:getName() and type(entry.payload and entry.payload.pylons)=="table" then
            local out={}
            for station,pylon in pairs(entry.payload.pylons) do
              local id=tostring(pylon.CLSID or ""):upper()
              local pod=id:find("ALQ_249_MID_BAND",1,true) and "ALQ249_MID"
                or id:find("ALQ_99_LO_BAND",1,true) and "ALQ99_LOW"
                or id:find("ALQ_99_HI_BAND",1,true) and "ALQ99_HIGH"
              local n=tonumber(id:match("PYLON_(%d+)")) or tonumber(station)
              if pod and (n==3 or n==6 or n==9) then out[#out+1]={"P"..n,pod} end
            end
            table.sort(out,function(a,b) return a[1]<b[1] end)
            return out,"MISSION"
          end
        end
      end
    end
  end
  return nil,"MANUAL"
end
function vrJam.ensure(st)
  local manual=st.loadoutSource==nil or st.loadoutSource=="MANUAL"
  if manual and st._manualLoadout~=st.loadout then
    st._podSpecs=vrJam.manualSpecs(st.loadout or DEFAULTS.loadout)
    st._manualLoadout=st.loadout
  end
  local old={}
  for _,pod in ipairs(st.jammingPods or {}) do old[pod.id]=pod end
  local pods={}
  for _,spec in ipairs(st._podSpecs or {}) do
    local pod=old[spec[1]]
    local newPod=not pod or pod._specKind~=spec[2]
    if newPod then
      pod={id=spec[1],type=spec[2],mode="BARRAGE",role="ATTACK",power=st.power or "NORM",
        band=spec[2]=="ALQ99_LOW" and "L_S" or "X",heat=manual and old[spec[1]] and old[spec[1]].heat or 0,
        coolingUntil=manual and old[spec[1]] and old[spec[1]].coolingUntil or 0,analysisTracks={},
        busy=manual and old[spec[1]] and old[spec[1]].busy or {}}
      pod._specKind=spec[2]; pod._new=true
    end
    pods[#pods+1]=pod
  end
  st.jammingPods=pods
  do
    for i,pod in ipairs(pods) do
      if pod._new or st._appliedPreset~=st.jamPreset then
      local protect=st.jamPreset=="DEFENSIVE" or (st.jamPreset=="BALANCED" and #pods>=2 and i==#pods)
      pod.role=protect and "PROTECT" or "ATTACK"
      if protect then pod.mode="DECEPTION" end
      pod.analysisTracks={}; pod._new=nil
      end
    end
    st._appliedPreset=st.jamPreset
  end
  local current={}
  for _,pod in ipairs(pods) do current[pod.id]=pod.type end
  for id,pod in pairs(old) do
    if current[id]~=pod.type then
      for _,pick in pairs(pod.picks or {}) do if pick then manualRemoveTarget(st,pick.name) end end
      st.menusBuilt=false
      if vrJam.releasePod and st.unitName then vrJam.releasePod(st,id,timer.getTime()) end
    end
  end
  for _,pod in ipairs(pods) do if not old[pod.id] then st.menusBuilt=false end end
end
local function refreshJammerLoadout(unit,st,reset)
  local specs,source=vrJam.detect(unit)
  if source=="MANUAL" and st.loadoutSource~="MANUAL" then st._manualLoadout=nil end
  st.loadoutAuto=specs~=nil
  st.loadoutSource=source
  if specs then
    st._podSpecs=specs
    local n99,n249=0,0
    for _,spec in ipairs(specs) do if spec[2]=="ALQ249_MID" then n249=n249+1 else n99=n99+1 end end
    st.loadout=jammerCombination(n99,n249) or (n99+n249==0 and "NONE" or "CUSTOM")
    st.loadoutMessage=(source=="LIVE" and "Installed" or "Mission").." CJS pods: "..(#specs==0 and "NONE" or st.loadout)..(source=="LIVE" and n99>0 and " (ALQ-99 bands inferred by station)" or "")
  else
    st.loadout=(not reset and st.loadout and st.loadout~="NONE" and st.loadout~="CUSTOM" and st.loadout) or DEFAULTS.loadout
    st.loadoutMessage="Select simulated jammer pods manually in CONFIGURE"
  end
  local layout=""
  for _,spec in ipairs(st._podSpecs or {}) do layout=layout..spec[1]..spec[2] end
  if st._podLayout~=layout then st._podLayout=layout; st.menusBuilt=false end
  computeAllocation(st)
end
vrJam.refresh=refreshJammerLoadout
function vrJam.summary(st,name,now)
  local track=st.esm and st.esm.tracks and st.esm.tracks[name]
  if not track or not vrJam.trackSummary then return nil end
  local u=Unit.getByName(name)
  if not safeExists(u) or track.object~=u or track.unitId~=tostring(u:getID()) then return nil end
  local summary=vrJam.trackSummary(track,now)
  if summary.state~="FRESH" or summary.age>6 or not summary.northM then return nil end
  return summary,track
end
function vrJam.profile(unit)
  local ok,kind=pcall(function() return unit:getTypeName() end)
  return vrJam.profiles and vrJam.profiles.lookup(ok and kind or "") or {effects=false,band="UNKNOWN",tier=3,analysisSeconds=30}
end
function vrJam.supports(pod,band)
  return vrJam.profiles and vrJam.profiles.supports(pod.type,band) or false
end
function vrJam.analysisKey(u,track,pod)
  return tostring(u:getID())..":"..tostring(track.id)..":"..tostring(track.rebuildEpoch or 0)..":"..pod.band
end
function vrJam.ready(pod,st,u,now,summary,track)
  local name=u:getName()
  local record=pod.analysisTracks[name]
  local key=vrJam.analysisKey(u,track,pod)
  if not record or record.key~=key then record={key=key,seconds=0,last=now,sample=track.lastObserved}; pod.analysisTracks[name]=record end
  local profile=vrJam.profile(u)
  local emitting,radar=pcall(function() return u:getRadar() end)
  local sample=track.lastObserved or now
  local delta=math.max(0,math.min(2,sample-(record.sample or sample)))
  if summary.quality>=4 and emitting and radar==true and now-record.last<=3 and sample-(record.sample or sample)<=3 then record.seconds=record.seconds+delta end
  record.last=now; record.sample=sample
  local required=profile.analysisSeconds or 30
  pod.analysis=math.floor(100*math.min(1,record.seconds/required))
  return record.seconds>=required
end
function vrJam.score(now,jammer,st,pod,u,assignedCount,analyse)
  local profile=vrJam.profile(u)
  if not profile.effects then return nil,"UNSUPPORTED" end
  if not vrJam.supports(pod,profile.band) or pod.band~=profile.band then return nil,"BAND MISMATCH" end
  if now<(pod.coolingUntil or 0) then return nil,"COOLING" end
  local summary,track=vrJam.summary(st,u:getName(),now)
  local owned=AEA.targets[u:getName()]
  local hold=owned and owned.ownsEmission and owned.jammer==st.unitName and owned.podId==pod.id
    and owned.effectMode==pod.mode and now<owned.jamUntil
  if hold then
    local heldTrack=st.esm and st.esm.tracks[u:getName()]
    if not heldTrack or heldTrack.object~=u or heldTrack.unitId~=tostring(u:getID()) or heldTrack.id~=owned.trackId then hold=false
    else track=heldTrack; summary={quality=owned.trackQuality,age=now-heldTrack.lastObserved} end
  end
  local minQ=pod.mode=="DECEPTION" and 4 or vrJam.barrageMinQuality
  if not summary or summary.quality<minQ then return nil,"Q"..minQ.." REQUIRED" end
  local jp,ep=jammer:getPoint(),u:getPoint()
  local range=mToNm(dist2D(jp,ep)); local tier=profile.tier or 3
  local burn=burnThroughNmForTier(tier)
  if range<=burn then return nil,"BURNTHROUGH" end
  if not hasLOS(jp,ep) then return nil,"MASKED" end
  local rel=(bearingDeg(jp,ep)-getHeadingDeg(jammer))%360
  if pod.type=="ALQ249_MID" and not (rel<=60 or rel>=300 or (rel>=120 and rel<=240)) then return nil,"OUT OF SECTOR" end
  if st.dir~="AUTO" and not inSector(jammer,ep,st.dir) then return nil,"OUT OF SECTOR" end
  local maxRange=pod.type=="ALQ249_MID" and 80 or 65
  if pod.mode=="BARRAGE" then maxRange=maxRange*powerMods(pod.power).rangeMul end
  if range>=maxRange then return nil,"OUT OF RANGE" end
  local ready=true
  if pod.mode=="DECEPTION" and not hold then
    if analyse then ready=vrJam.ready(pod,st,u,now,summary,track)
    else
      local r=pod.analysisTracks[u:getName()]
      ready=r and r.key==vrJam.analysisKey(u,track,pod) and r.seconds>=(profile.analysisSeconds or 30)
    end
  end
  if hold and pod.mode=="DECEPTION" then pod.analysis=100 end
  local modern=tier>=3
  local ngj=pod.type=="ALQ249_MID"
  local base=pod.mode=="DECEPTION" and (ngj and (modern and .95 or .99) or (modern and .65 or .88))
    or (ngj and (modern and .40 or tier==2 and .65 or .75) or (modern and .23 or tier==2 and .45 or .65))
  local quality=pod.mode=="DECEPTION" and (summary.quality>=5 and 1 or .95)
    or ({[3]=.60,[4]=1,[5]=1})[summary.quality] or 0
  local shape=(pod.mode~="DECEPTION" and range<25) and (range-burn)/math.max(1,25-burn) or range<=60 and 1 or (maxRange-range)/math.max(1,maxRange-60)
  local probability=base*quality*clamp01(shape)
  if pod.mode=="BARRAGE" then
    probability=probability*(pod.power=="LOW" and .75 or pod.power=="HIGH" and 1.15 or 1)/math.max(1,assignedCount or 1)
  end
  return {unit=u,targetName=u:getName(),score=ready and clamp01(probability) or 0,rangeNm=range,tier=tier,
    pod=pod,ready=ready,profile=profile,trackId=track.id,trackQuality=summary.quality},ready and "READY" or "ANALYSING"
end
function vrJam.threatens(unit,jammer)
  local ok,on,interest=pcall(function() return unit:getRadar() end)
  if not ok or not on or not safeExists(interest) then return false end
  local valid,protects=pcall(function()
    return interest:getName()==jammer:getName() or (DEF_PROTECT_FLIGHT and
      interest:getGroup():getName()==jammer:getGroup():getName())
  end)
  return valid and protects
end
function vrJam.run(now,jammer,st)
  computeAllocation(st)
  st.jammedSams={}; st.usedTargets=0
  if not st.xmit or not safeExists(jammer) then releaseOwnedExcept(st.unitName,nil,now); st.assigned={} return end
  local candidates={}
  for _,u in ipairs(scanEmitters(enemySideOf(jammer))) do
    local name=u:getName()
    if radarAvailable(u) and u:getCoalition()==enemySideOf(jammer) then candidates[#candidates+1]=u end
  end
  local order={}
  for i,name in ipairs(st.manualOrder or {}) do order[name]=i end
  table.sort(candidates,function(a,b)
    local an,bn=a:getName(),b:getName()
    if st.targetingMode=="MANUAL" and order[an]~=order[bn] then return (order[an] or 999)<(order[bn] or 999) end
    local aa,bb=st.assigned and st.assigned[an],st.assigned and st.assigned[bn]
    if aa~=bb then return aa==true end
    return an<bn
  end)
  local keep,claimed={},{}
  local reserved={}
  for _,pod in ipairs(st.jammingPods) do
    for slot,pick in pairs(pod.picks or {}) do
      if pick and slot<=pod.capacity and pod.role=="ATTACK" and st.manualTargets[pick.name] then
        reserved[pick.name]=pod.id..":"..slot
      end
    end
  end
  for _,pod in ipairs(st.jammingPods) do
    pod.channelStates={}; pod.slotAnalysis={}; pod.slots={}
    pod.used=0; pod.analysis=0; pod.state=not st.xmit and "OFF" or "IDLE"
    if now<(pod.coolingUntil or 0) then pod.state="COOLING"
    elseif pod.role=="ATTACK" then
      local selected={}; local analyses={}
      for slot=1,pod.capacity do
        local pick=pod.picks and pod.picks[slot]
        if pick and not st.manualTargets[pick.name] then pod.picks[slot]=false; pick=false end
        if pick then pod.slots[slot]=pick.name end
        for _,u in ipairs(candidates) do
          local name=u:getName()
          local current=st.esm and st.esm.tracks[name]
          local pinned=pick and name==pick.name and u==pick.object and tostring(u:getID())==pick.unitId
            and current and current.id==pick.trackId
          if pick~=false and (pick==nil or pinned) and not claimed[name] and
              (not reserved[name] or reserved[name]==pod.id..":"..slot) and
              (st.targetingMode~="MANUAL" or st.manualTargets[name]) then
            local t,reason=vrJam.score(now,jammer,st,pod,u,1,true)
            if t then
              t.channel=slot; selected[#selected+1]=t; claimed[name]=true; pod.slots[slot]=name
              pod.slotAnalysis[slot]=pod.analysis or 0; analyses[name]=pod.analysisTracks[name]
              break
            elseif pinned then pod.channelStates[slot]=reason end
            if pod.state=="IDLE" then pod.state=reason end
          end
        end
      end
      if #selected==0 then
        for name,record in pairs(pod.analysisTracks) do
          if now-(record.sample or -1000)<=90 then analyses[name]=record end
        end
      end
      pod.analysisTracks=analyses; pod.used=#selected
      for _,t in ipairs(selected) do
        if pod.mode=="BARRAGE" then t.score=t.score/math.max(1,#selected) end
        local ts=AEA.targets[t.targetName]
        if t.ready then
          keep[t.targetName]=true; st.usedTargets=st.usedTargets+1
          ts=engageRadar(now,jammer,st,t)
          pod.state=ts and ts.jammer and ts.jammer~=st.unitName and "IN USE" or "ACTIVE"
        else pod.state="ANALYSING" end
        pod.channelStates[t.channel]=t.ready and "READY" or "ANALYSING"
        local line=t.ready and jammedSamLine(now,jammer,t,ts) or t.targetName.." ANALYSING "..pod.analysis.."%"
        if line then st.jammedSams[#st.jammedSams+1]=line end
      end
    elseif pod.mode=="DECEPTION" then
      -- Defensive readiness comes from exactly the same fresh, attributed radar
      -- track and usable analysis; no free emergency override.
      local retained={}
      local guardCandidates={}
      for _,u in ipairs(candidates) do
        local profile=vrJam.profile(u)
        if profile.effects and (profile.role=="FIRE_CONTROL" or profile.role=="MULTIFUNCTION") then
          guardCandidates[#guardCandidates+1]=u
        end
      end
      table.sort(guardCandidates,function(a,b)
        local aa,bb=vrJam.threatens(a,jammer),vrJam.threatens(b,jammer)
        if aa~=bb then return aa end
        return a:getName()<b:getName()
      end)
      for _,u in ipairs(guardCandidates) do
        if pod.used>=pod.capacity then break end
        local t,reason=vrJam.score(now,jammer,st,pod,u,1,true)
        if t then
          retained[u:getName()]=pod.analysisTracks[u:getName()]; pod.used=pod.used+1; pod.state=reason
          pod.slots[pod.used]=u:getName(); pod.channelStates[pod.used]=t.ready and "ARMED" or "ANALYSING"
          pod.slotAnalysis[pod.used]=pod.analysis or 0
        end
      end
      pod.analysisTracks=retained
    end
  end
  releaseOwnedExcept(st.unitName,keep,now); st.assigned=keep
  if #st.jammedSams==0 then st.jammedSams[1]="NO ELIGIBLE TRACKS / CHECK POD STATUS" end
end
-- Missile deletion is a DCS approximation, permitted only with positive
-- radar guidance metadata, a protected target and an unambiguous guiding radar.
function vrJam.defend(now,jammer,st)
  if not st.xmit or not safeExists(jammer) then return end
  local checked,valid=pcall(function()
    local pilot=jammer:getPlayerName()
    return type(pilot)=="string" and pilot~="" and pilot==st.pilot and tostring(jammer:getID())==st.unitId
      and st.esm and st.esm.identity==st.unitId.."/"..pilot.."/"..tostring(jammer:getCoalition())
  end)
  if not checked or not valid then
    st.xmit=false; releaseOwnedExcept(st.unitName,nil,now); st.assigned={}
    for _,pod in ipairs(st.jammingPods or {}) do pod.analysisTracks={} end
    return
  end
  computeAllocation(st)
  local enemy=enemySideOf(jammer)
  for id,entry in pairs(AEA.trackedMissiles) do
    local m=entry.missile
    if not safeExists(m) or now-(entry.created or now)>600 then AEA.trackedMissiles[id]=nil
    elseif entry.coal==enemy then
      local okDesc,desc=pcall(function() return m:getDesc() end)
      local gt=Weapon and Weapon.GuidanceType
      local radarGuided=okDesc and desc and gt and (desc.guidance==gt.RADAR_ACTIVE or desc.guidance==gt.RADAR_SEMI_ACTIVE)
      local okTarget,protected=pcall(function() return m:getTarget() end)
      if radarGuided and okTarget and safeExists(protected) and missileAimedAt(m,jammer)==true then
        local okP,mp,tp=pcall(function() return m:getPoint(),protected:getPoint() end)
        if okP and get3DDist(mp,tp)<=10*1852 and missileClosing(m,tp,mp,0) and
            (not st.defDir or inSector(jammer,mp,st.defDir)) then
          entry.def=entry.def or {}
          if not entry.def[st.unitName] then
            -- Do not infer the guiding radar from launcher-group membership.
            -- getRadar's interest object must identify this protected aircraft;
            -- a shot from a standalone tracking radar is also unambiguous.
            local guiding=nil; local ambiguous=false
            local group=groupByName(entry.launcherGroup)
            if group then
              local ok,units=pcall(function() return group:getUnits() end)
              if ok then
                for _,u in ipairs(units) do
                  local profile=safeExists(u) and vrJam.profile(u)
                  if profile and profile.effects and (profile.role=="FIRE_CONTROL" or profile.role=="MULTIFUNCTION") then
                    local observed,on,interest=pcall(function() return u:getRadar() end)
                    local matched=false
                    if observed and on and interest then
                      pcall(function() matched=interest:getName()==protected:getName() end)
                    end
                    if observed and on and u:getName()==entry.launcher and tostring(u:getID())==entry.launcherId then matched=true end
                    if matched then if guiding then ambiguous=true else guiding=u end end
                  end
                end
              end
            end
            if guiding and not ambiguous then
              local readyButBusy=false
              for _,pod in ipairs(st.jammingPods) do
                if pod.role=="PROTECT" and pod.mode=="DECEPTION" then
                  local t=vrJam.score(now,jammer,st,pod,guiding,1,false)
                  if t and t.ready then
                    local slot
                    for i=1,pod.capacity do
                      if now>=(pod.busy[i] or 0) then slot=i; break end
                    end
                    if not slot then readyButBusy=true end
                    if slot then
                      pod.busy[slot]=now+10
                      entry.def[st.unitName]={resolved=true,pod=pod.id,success=_rand()<t.score}
                      if entry.def[st.unitName].success then
                        -- No explosion: a cosmetic blast can damage nearby units.
                        local destroyed=pcall(function() m:destroy() end)
                        if destroyed then AEA.trackedMissiles[id]=nil end
                        msgToUnit(jammer,"[AEA] DECEPTION: missile defeat command",4)
                      end
                      break
                    end
                  end
                end
              end
              if readyButBusy and not entry.def[st.unitName] then entry.def[st.unitName]={resolved=true,success=false} end
            end
          end
        end
      end
    end
  end
end
function vrJam.releasePod(st,id,now)
  for _,ts in pairs(AEA.targets) do
    if ts.ownsEmission and ts.jammer==st.unitName and ts.podId==id then releaseJam(ts,now,0) end
  end
end
function vrJam.heat(now,jammer,st)
  computeAllocation(st)
  local hottest,allCooling,nextReady=0,#st.jammingPods>0,math.huge
  for _,pod in ipairs(st.jammingPods) do
    local cooling=now<(pod.coolingUntil or 0)
    local active=st.xmit and not cooling
    local power=pod.mode=="DECEPTION" and "NORM" or pod.power
    local cap=active and (power=="LOW" and 60 or power=="NORM" and 85 or 100) or 100
    local rate=active and (pod.mode=="DECEPTION" and .08 or power=="LOW" and .10 or power=="HIGH" and .30 or .20) or -.30
    local dt=st._lastPodHeat and math.max(0,math.min(2,now-st._lastPodHeat)) or .5
    pod.heat=pod.heat or 0
    if pod.heat>cap then pod.heat=math.max(cap,pod.heat-.3*dt)
    else pod.heat=clamp(pod.heat+rate*dt,0,cap) end
    if active and pod.heat>=100 then
      pod.coolingUntil=now+120; pod.analysisTracks={}; pod.busy={}; cooling=true
      vrJam.releasePod(st,pod.id,now)
      msgToUnit(jammer,"[AEA] "..pod.id.." OVERHEAT - COOLING 120s",5)
    end
    hottest=math.max(hottest,pod.heat)
    if not cooling then allCooling=false else nextReady=math.min(nextReady,pod.coolingUntil) end
  end
  st._lastPodHeat=now; st.heat=hottest; st.lockoutUntil=allCooling and nextReady or 0
  if allCooling then st.xmit=false end
end
function vrJam.command(st,action,value,now)
  vrJam.ensure(st)
  local id,setting=value:match("^(P[369]):([A-Z%d_]+)$")
  if not id then return false,"Invalid pod setting" end
  for _,pod in ipairs(st.jammingPods) do
    if pod.id==id then
      local changed=false
      if action=="pod_mode" and (setting=="BARRAGE" or setting=="DECEPTION") then
        if setting=="BARRAGE" and pod.role=="PROTECT" then return false,"PROTECT requires DECEPTION" end
        pod.mode=setting; changed=true
      elseif action=="pod_role" and (setting=="ATTACK" or setting=="PROTECT") then
        if setting=="PROTECT" and pod.mode~="DECEPTION" then return false,"PROTECT requires DECEPTION" end
        pod.role=setting; changed=true
      elseif action=="pod_band" and vrJam.supports(pod,setting) then pod.band=setting; changed=true
      elseif action=="pod_power" and pod.mode=="BARRAGE" and (setting=="LOW" or setting=="NORM" or setting=="HIGH") then pod.power=setting
      elseif action=="pod_type" and st.loadoutSource=="MANUAL" and pod.type~="ALQ249_MID" and (setting=="ALQ99_LOW" or setting=="ALQ99_HIGH") then
        pod.type=setting; pod.band=setting=="ALQ99_LOW" and "L_S" or "X"; st.menusBuilt=false; changed=true
      else return false,"Unsupported pod setting" end
      if changed then
        pod.analysisTracks={}; vrJam.releasePod(st,id,now)
        if action=="pod_mode" or action=="pod_role" then st.jamPreset="CUSTOM"; st._appliedPreset="CUSTOM" end
      end
      computeAllocation(st)
      return true,"Applied "..id
    end
  end
  return false,"Pod no longer installed"
end
function vrJam.prune(st)
  for _,pod in ipairs(st.jammingPods) do
    local remove={}
    for slot,pick in pairs(pod.picks or {}) do
      if pick and (slot>pod.capacity or pod.role~="ATTACK") then remove[#remove+1]={slot,pick.name} end
    end
    for _,entry in ipairs(remove) do
      manualRemoveTarget(st,entry[2]); pod.picks[entry[1]]=nil
      if pod.slots then pod.slots[entry[1]]=nil end
      pod.analysisTracks[entry[2]]=nil
      local ts=AEA.targets[entry[2]]
      if ts and ts.jammer==st.unitName and ts.podId==pod.id then releaseJam(ts,timer.getTime(),0) end
    end
  end
end
function vrJam.select(unit,st,value,now)
  if not safeExists(unit) or not st.pilot or unit:getPlayerName()~=st.pilot or tostring(unit:getID())~=st.unitId then
    return false,"Aircraft occupant changed" end
  vrJam.refresh(unit,st)
  local id,index,trackId=value:match("^(P[369]):([12]):([A-Z%d]+)$")
  if not id or #value>24 then return false,"Invalid channel selection" end
  computeAllocation(st)
  local pod
  for _,p in ipairs(st.jammingPods) do if p.id==id then pod=p end end
  index=tonumber(index)
  if not pod or index>pod.capacity then return false,"Channel no longer available" end
  if pod.role~="ATTACK" then return false,"PROTECT channels are automatic" end
  local target,object
  if trackId~="NONE" then
    for name,track in pairs(st.esm and st.esm.tracks or {}) do
      if track.id==trackId then
        local summary=vrJam.summary(st,name,now)
        object=Unit.getByName(name)
        local profile=vrJam.profile(object)
        if not summary or summary.quality<(pod.mode=="DECEPTION" and 4 or vrJam.barrageMinQuality) then return false,"Track quality or freshness insufficient" end
        if not profile.effects or profile.band~=pod.band then return false,"Target band unsupported by this pod setting" end
        if not radarAvailable(object) or object:getCoalition()~=enemySideOf(unit) then return false,"Target no longer eligible" end
        target={name=name,trackId=trackId,unitId=tostring(object:getID()),object=object}
      end
    end
    if not target then return false,"Track no longer available" end
    for _,other in ipairs(st.jammingPods) do
      if other.role=="ATTACK" then
        for slot=1,other.capacity do
          local pick=other.picks and other.picks[slot]
          local name=pick and pick.name or other.slots and other.slots[slot]
          if name==target.name and st.manualTargets[name] and not (other==pod and slot==index) then return false,"Target already assigned to another channel" end
        end
      end
    end
  end
  pod.picks=pod.picks or {}; pod.slots=pod.slots or {}
  local old=pod.picks[index] and pod.picks[index].name or pod.slots[index]
  local after=manualSelectedCount(st)-(old and st.manualTargets[old] and (not target or target.name~=old) and 1 or 0)
  if target and not st.manualTargets[target.name] and after>=effMaxTargets(st) then
    return false,"No free attack channel" end
  if old and (not target or target.name~=old) then
    manualRemoveTarget(st,old); pod.analysisTracks[old]=nil
    local ts=AEA.targets[old]
    if ts and ts.jammer==st.unitName and ts.podId==id then releaseJam(ts,now,0) end
  end
  if target then
    if not manualAddTarget(st,target.name) then return false,"Attack selection capacity exceeded" end
    st.targetingMode="MANUAL"
  end
  pod.picks[index]=target or false; pod.slots[index]=target and target.name or nil
  pod.channelStates=pod.channelStates or {}; pod.channelStates[index]="STANDBY"
  st.nextManualMenuRefresh=0
  return true,"Applied "..id.." channel "..index
end
function vrJam.addChannelMenus(unit,st,parent)
  local gid=unit:getGroup():getID()
  for _,pod in ipairs(st.jammingPods or {}) do
    if pod.role=="ATTACK" then
      for slot=1,pod.capacity do
        local id,index=pod.id,slot
        local menu=missionCommands.addSubMenuForGroup(gid,id.." / CHANNEL "..index,parent)
        local function add(label,trackId)
          missionCommands.addCommandForGroup(gid,label,menu,function()
            local ok,message=vrJam.select(unit,st,id..":"..index..":"..trackId,timer.getTime())
            msgToUnit(unit,"[AEA] "..message,4)
          end)
        end
        add("CLEAR CHANNEL","NONE")
        local choices={}
        for name,track in pairs(st.esm and st.esm.tracks or {}) do
          local summary=vrJam.summary(st,name,timer.getTime())
          local profile=vrJam.profile(Unit.getByName(name))
          if summary and summary.quality>=(pod.mode=="DECEPTION" and 4 or vrJam.barrageMinQuality) and profile.effects and profile.band==pod.band then
            choices[#choices+1]={id=track.id,label=track.id.." "..vrRadarLabel(Unit.getByName(name)).." Q"..summary.quality}
          end
        end
        table.sort(choices,function(a,b) return a.id<b.id end)
        for i=1,math.min(8,#choices) do add(choices[i].label,choices[i].id) end
      end
    end
  end
end
function vrJam.channelReport(st,pod,slot,now)
  local pick=pod.picks and pod.picks[slot]
  local name=pod.role=="ATTACK" and pick and pick.name or pod.slots and pod.slots[slot]
  if not name or (pod.role=="ATTACK" and not st.manualTargets[name]) then
    return {""}
  end
  local track=st.esm and st.esm.tracks[name]
  local u=Unit.getByName(name)
  local valid=track and safeExists(u) and track.object==u and track.unitId==tostring(u:getID())
    and (not pick or (pick.object==u and pick.unitId==tostring(u:getID()) and pick.trackId==track.id))
  local summary=valid and vrJam.trackSummary(track,now)
  local label=vrRadarLabel and vrRadarLabel(u) or name
  label=tostring(label)
  local count=math.min(24,#label)
  while count>0 and label:byte(count+1) and label:byte(count+1)>=128 and label:byte(count+1)<192 do count=count-1 end
  label=label:sub(1,count)
  local state=pod.channelStates and pod.channelStates[slot] or "STANDBY"
  if not valid then state="TARGET LOST"
  elseif not st.xmit then state="STANDBY"
  elseif now<(pod.coolingUntil or 0) then state="COOLING"
  else
    local ts=AEA.targets[name]
    if ts and ts.jammer and ts.jammer~=st.unitName then state="IN USE"
    elseif pod.role=="ATTACK" and ts and ts.podId==pod.id then
      if ts.state=="JAMMED" then
        local ok,on=pcall(function() return u:getRadar() end)
        state=ok and on==false and "JAMMED" or "SUPPRESSING"
      elseif ts.state=="WINDOW" then state="REACQ"
      elseif ts.state=="RELEASING" then state="RESTORE PENDING"
      elseif ts.state=="UNAVAILABLE" then state="CTRL FAILED" end
    end
  end
  local range=false
  local own=Unit.getByName(st.unitName)
  if summary and summary.northM and safeExists(own) then
    local p=own:getPoint(); range=math.floor(math.sqrt((p.x-summary.northM)^2+(p.z-summary.eastM)^2)/1852*10+.5)/10
  end
  return {valid and track.id or pick and pick.trackId or "",label,state,summary and summary.quality or 0,
    pod.slotAnalysis and pod.slotAnalysis[slot] or 0,range}
end
function vrJam.report(st)
  computeAllocation(st)
  local out={}
  for _,pod in ipairs(st.jammingPods) do
    local channels={}
    for slot=1,pod.capacity do channels[slot]=vrJam.channelReport(st,pod,slot,timer.getTime()) end
    out[#out+1]={id=pod.id,type=pod.type,band=pod.band,mode=pod.mode,role=pod.role,power=pod.power,channels=channels,
      heat=math.floor(pod.heat or 0),capacity=pod.capacity,used=pod.used or 0,state=pod.state or "IDLE",analysis=pod.analysis or 0}
  end
  return out
end

local function ensureJammerState(unit)
  local name=unit:getName()
  local existing=AEA.jammers[name]
  if existing then
    local pilot=unit:getPlayerName()
    local id=tostring(unit:getID())
    if existing.pilot~=pilot or existing.unitId~=id then
      releaseOwnedExcept(name,nil,timer.getTime())
      existing.xmit=false
      existing.assigned={}
      existing.jammedSams={}
      existing.jammingPods=nil; existing._appliedPreset=nil; existing.esm=nil
      manualClearTargets(existing)
    end
    existing.pilot=pilot; existing.unitId=id
    refreshJammerLoadout(unit,existing)
    return existing
  end
  local st={}
  for k,v in pairs(DEFAULTS) do st[k]=v end
  st.unitName=name
  st.pilot=unit:getPlayerName(); st.unitId=tostring(unit:getID())
  refreshJammerLoadout(unit,st)
  st.groupId=unit:getGroup():getID()
  st.lastHeartbeat=0
  st.lastStatusPush=0
  st.nextEaTick=0
  st.nextRwrTick=0
  st.rwrLastMsg=""
  st.jammedSams={}
  st.lockoutUntil=0
  st.menusBuilt=false
  st.heat=0
  st._tickCount=0
  st._lastCompactHeader=0
  st._lastCompactSignature=""
  st.manualTargets={}
  st.manualOrder={}
  st.manualTargetsMenu=nil
  st.targetingRootMenu=nil
  st.rootMenu=nil
  st.nextManualMenuRefresh=0
  st.nextDefKill=0
  computeAllocation(st)
  AEA.jammers[name]=st
  return st
end

-- =========================================================
-- F10 MENUS (v1.65 layout)
-- AEA MENU
--   XMIT | TARGETING | JAMMER PRESET | RWR / HTS | ADVANCED
-- =========================================================
local vrEsmMenu
local function buildMenusForUnit(unit,st)
  local gid=unit:getGroup():getID()
  local sub=function(title,parent) return missionCommands.addSubMenuForGroup(gid,title,parent) end
  local cmd=function(title,parent,fn) return missionCommands.addCommandForGroup(gid,title,parent,fn) end

  if st.rootMenu then pcall(missionCommands.removeItemForGroup,gid,st.rootMenu) end
  local root=sub("AEA MENU")
  st.rootMenu=root
  if vrEsmMenu then vrEsmMenu(unit,st,root) end

  -- ================= XMIT =================
  local xmit=sub("XMIT",root)
  cmd("ON",xmit,function()
    local now=timer.getTime()
    if st.lockoutUntil and now<st.lockoutUntil then
      msgToUnit(unit,string.format("[AEA] JMRS COOLING %.0fs",st.lockoutUntil-now),4)
      return
    end
    st.xmit=true
    computeAllocation(st)
    msgToUnit(unit,"[AEA] XMIT - "..allocTextLong(st),5)
    pushStatus(st,unit,true)
  end)
  cmd("OFF",xmit,function()
    st.xmit=false
    st.jammedSams={}
    releaseOwnedExcept(st.unitName,nil,timer.getTime())
    st.assigned={}
    msgToUnit(unit,"[AEA] OFF",4)
  end)

  -- ================= TARGETING =================
  -- MANUAL TARGETS is (re)built dynamically by rebuildManualTargetMenu()
  -- and is always added last, so it stays below AUTO / MANUAL.
  local tgt=sub("TARGETING",root)
  st.targetingRootMenu=tgt
  cmd("AUTO",tgt,function()
    st.targetingMode="AUTO"
    msgToUnit(unit,"[AEA] TARGETING: AUTO",4)
    pushStatus(st,unit,true)
  end)
  cmd("MANUAL",tgt,function()
    st.targetingMode="MANUAL"
    msgToUnit(unit,"[AEA] TARGETING: MANUAL",4)
    st.nextManualMenuRefresh=0
    pushStatus(st,unit,true)
  end)

  -- ================= JAMMER PRESET =================
  local presetMenu=sub("JAMMER PRESET",root)
  local function setPreset(p)
    st.jamPreset=p
    computeAllocation(st)
    msgToUnit(unit,"[AEA] PRESET: "..allocTextLong(st),5)
    pushStatus(st,unit,true)
    st.nextManualMenuRefresh=0
  end
  cmd("ALL OFFENSIVE",presetMenu,function() setPreset("OFFENSIVE") end)
  cmd("BALANCED",presetMenu,function() setPreset("BALANCED") end)
  cmd("ALL DEFENSIVE",presetMenu,function() setPreset("DEFENSIVE") end)

  -- ================= RWR / HTS =================
  local rwrMenu=sub("RWR / HTS",root)
  cmd("ON",rwrMenu,function()
    st.rwr=true
    msgToUnit(unit,"[AEA] RWR/HTS: ON",3)
  end)
  cmd("OFF",rwrMenu,function()
    st.rwr=false
    for key,_ in pairs(AEA.rwrMarkers) do clearRwrMarker(key) end
    msgToUnit(unit,"[AEA] RWR/HTS: OFF",3)
  end)
  cmd("NORMAL",rwrMenu,function()
    st.rwrMode="NORMAL"
    msgToUnit(unit,"[AEA] RWR/HTS MODE: NORMAL",4)
  end)
  cmd("STICKY",rwrMenu,function()
    st.rwrMode="STICKY"
    msgToUnit(unit,"[AEA] RWR/HTS MODE: STICKY",4)
  end)
  cmd("CLEAR MARKERS",rwrMenu,function()
    for key,_ in pairs(AEA.rwrMarkers) do clearRwrMarker(key) end
    msgToUnit(unit,"[AEA] RWR/HTS: MARKERS CLEARED",4)
  end)

  -- ================= ADVANCED =================
  local adv=sub("ADVANCED",root)

  -- STATUS
  local stat=sub("STATUS",adv)
  cmd("COMPACT",stat,function()
    st.displayMode="COMPACT"
    msgToUnit(unit,"[AEA] DISPLAY: COMPACT",4)
    pushStatus(st,unit,true)
  end)
  cmd("FULL",stat,function()
    st.displayMode="FULL"
    msgToUnit(unit,"[AEA] DISPLAY: FULL",4)
    pushStatus(st,unit,true)
  end)

  -- LOADOUT
  local lo=sub("LOADOUT",adv)
  for _,opt in ipairs({
    {"1x ALQ-99","1xALQ99"},
    {"2x ALQ-99","2xALQ99"},
    {"3x ALQ-99","3xALQ99"},
    {"2x ALQ-249","2xALQ249"},
    {"2x ALQ-249, 1x ALQ-99","2xALQ249_1xALQ99"},
  }) do
    cmd(opt[1],lo,function()
      refreshJammerLoadout(unit,st)
      if st.loadoutAuto then
        msgToUnit(unit,"[AEA] Loadout is detected from installed CJS pods",4)
        return
      end
      st.loadout=opt[2]
      computeAllocation(st)
      msgToUnit(unit,"[AEA] LOADOUT: "..opt[1],4)
      msgToUnit(unit,"[AEA] "..allocTextLong(st),4)
      pushStatus(st,unit,true)
      st.nextManualMenuRefresh=0
    end)
  end

  -- Pod controls use station identity; callbacks revalidate rearm/jettison.
  local podsMenu=sub("PODS",adv)
  for _,entry in ipairs(st.jammingPods or {}) do
    local podId=entry.id
    local menu=sub(podId.." "..entry.type,podsMenu)
    local function option(title,parent,action,value)
      cmd(title,parent,function()
        refreshJammerLoadout(unit,st)
        local ok,message=vrJam.command(st,action,podId..":"..value,timer.getTime())
        msgToUnit(unit,"[AEA] "..message,4)
      end)
    end
    local mode=sub("MODE",menu)
    for _,value in ipairs({"BARRAGE","DECEPTION"}) do option(value,mode,"pod_mode",value) end
    local role=sub("ROLE",menu)
    for _,value in ipairs({"ATTACK","PROTECT"}) do option(value,role,"pod_role",value) end
    local power=sub("BARRAGE POWER",menu)
    for _,value in ipairs({"LOW","NORM","HIGH"}) do option(value,power,"pod_power",value) end
    local band=sub("BAND",menu)
    for _,value in ipairs({"VHF_UHF","L_S","C","X","KU"}) do
      if vrJam.supports(entry,value) then option(value,band,"pod_band",value) end
    end
    if st.loadoutSource=="MANUAL" and entry.type~="ALQ249_MID" then
      local kind=sub("SIMULATED ALQ-99",menu)
      for _,value in ipairs({"ALQ99_LOW","ALQ99_HIGH"}) do option(value,kind,"pod_type",value) end
    end
  end

  -- OFFENSIVE BIAS (st.dir)
  local dir=sub("OFFENSIVE BIAS",adv)
  for _,d in ipairs({"AUTO","FORWARD","LEFT","RIGHT","AFT"}) do
    cmd(d,dir,function()
      st.dir=d
      msgToUnit(unit,"[AEA] OFFENSIVE BIAS: "..d,3)
      pushStatus(st,unit,true)
    end)
  end

  -- DEFENSIVE SECTOR (st.defDir)
  local defDirMenu=sub("DEFENSIVE SECTOR",adv)
  cmd("ANY (no sector)",defDirMenu,function()
    st.defDir=nil
    msgToUnit(unit,"[AEA] DEFENSIVE SECTOR: ANY",4)
    pushStatus(st,unit,true)
  end)
  for _,d in ipairs({"FORWARD","LEFT","RIGHT","AFT"}) do
    cmd(d,defDirMenu,function()
      st.defDir=d
      msgToUnit(unit,"[AEA] DEFENSIVE SECTOR: "..d,4)
      pushStatus(st,unit,true)
    end)
  end

  -- MESSAGE LEVEL
  local msg=sub("MESSAGE LEVEL",adv)
  for _,m in ipairs({"LOW","NORM","DEBUG"}) do
    cmd(m,msg,function()
      st.messages=m
      msgToUnit(unit,"[AEA] MESSAGES: "..m,3)
      pushStatus(st,unit,true)
    end)
  end

  -- RESET DEFAULTS
  cmd("RESET DEFAULTS",adv,function()
    st.power=DEFAULTS.power
    st.band=DEFAULTS.band
    st.maxTargets=DEFAULTS.maxTargets
    st.dir=DEFAULTS.dir
    st.targetingMode=DEFAULTS.targetingMode
    if not st.loadoutAuto then st.loadout=DEFAULTS.loadout end
    st.jamPreset=DEFAULTS.jamPreset
    st._appliedPreset=nil
    for _,pod in ipairs(st.jammingPods or {}) do pod.mode="BARRAGE"; pod.power="NORM"; pod.analysisTracks={} end
    st.defDir=DEFAULTS.defDir
    st.displayMode=DEFAULTS.displayMode
    st.rwrMode=DEFAULTS.rwrMode
    st.nextDefKill=0
    manualClearTargets(st)
    for key,_ in pairs(AEA.rwrMarkers) do clearRwrMarker(key) end
    st.nextManualMenuRefresh=0
    computeAllocation(st)
    msgToUnit(unit,"[AEA] DEFAULTS",4)
    pushStatus(st,unit,true)
  end)
end

local function compactSignature(st)
  return string.format("%s\n%s\n%s\n%d\n%d\n%s\n%s",
    tostring(st.loadout or "?"),
    tostring(st.jamPreset or "?"),
    tostring(st.targetingMode or "?"),
    effMaxTargets(st),
    st.usedTargets or 0,
    tostring(st.displayMode or "COMPACT"),
    tostring(st.rwrMode or "NORMAL"))
end

local function updateAll(_,now)
  serviceTargets(now)
  for _,coal in ipairs({coalition.side.BLUE,coalition.side.RED}) do
    local ok,groups=pcall(function() return coalition.getGroups(coal,Group.Category.AIRPLANE) end)
    if ok and groups then
      for _,g in pairs(groups) do
        local okU,units=pcall(function() return g:getUnits() end)
        if okU and units then
          for _,u in pairs(units) do
            if u and u:isExist() then
              local uname=u:getName()
              if uname and string.sub(uname,1,#NAME_PREFIX)==NAME_PREFIX and u:getPlayerName()~=nil then
                local st=ensureJammerState(u)
                if not st.menusBuilt then buildMenusForUnit(u,st) st.menusBuilt=true end
                updateManualTargetMenu(now,u,st)
                runRWR(now,u,st)
                if st.messages=="LOW" and (now-st.lastHeartbeat)>=HEARTBEAT_SEC then heartbeat(st,u) st.lastHeartbeat=now end
                updateHeat(now,u,st)
                if now>=st.nextEaTick then
                  st.nextEaTick=now+EA_TICK_SEC
                  local okJ,errJ=pcall(runJamming,now,u,st)
                  if not okJ then env.error("[AEA] runJamming: "..tostring(errJ)) end
                  local okA,errA=pcall(runAircraftEffects,now,u,st)
                  if not okA then env.error("[AEA] runAircraftEffects: "..tostring(errA)) end
                end
                if st.xmit then
                  local mode=st.displayMode or "COMPACT"
                  local force=false
                  local sig=compactSignature(st)
                  if sig~=(st._lastCompactSignature or "") then st._lastCompactSignature=sig force=true end
                  if (now-(st.lastStatusPush or 0))>=NORM_STATUS_REFRESH_SEC then pushStatus(st,u,force) st.lastStatusPush=now end
                  if mode=="COMPACT" then
                    local last=st._lastCompactHeader or 0
                    if (now-last)>=COMPACT_HEADER_EVERY_SEC then st._lastCompactHeader=now pushStatus(st,u,true) st.lastStatusPush=now end
                  end
                end
              end
            end
          end
        end
      end
    end
  end
  return now+1
end

local function defenseTick(_,now)
  for uname,st in pairs(AEA.jammers) do
    if st.xmit then
      local u=Unit.getByName(uname)
      if safeExists(u) then
        local ok,err=pcall(runMissileDefense,now,u,st)
        if not ok then env.error("[AEA] runMissileDefense: "..tostring(err)) end
      end
    end
  end
  return now+DEF_TICK_SEC
end

timer.scheduleFunction(function(a,t)
  local ok,r=pcall(updateAll,a,t)
  if not ok then env.error("[AEA] updateAll: "..tostring(r)) return t+1 end
  return r
end,nil,timer.getTime()+1)

timer.scheduleFunction(function(a,t)
  local ok,r=pcall(defenseTick,a,t)
  if not ok then env.error("[AEA] defenseTick: "..tostring(r)) return t+1 end
  return r
end,nil,timer.getTime()+1.5)

-- =========================================================
-- Growler EW VR control API
-- UI adapter only: all gameplay remains in the existing AEA functions.
-- The DCS user hook calls these functions only after pilot authentication.
-- =========================================================
local function vrJsonString(value)
  local s=tostring(value or "")
  s=s:gsub("\\","\\\\"):gsub('"','\\"')
  s=s:gsub("\r","\\r"):gsub("\n","\\n"):gsub("\t","\\t")
  s=s:gsub("[%z\1-\31]",function(c) return string.format("\\u%04x",c:byte()) end)
  return '"'..s..'"'
end

-- Mission adapter version, independent of the unchanged v2.0 gameplay baseline
-- and the numeric wire-protocol version. Bump for every adapter change.
local VR_MISSION_VERSION = "1.20"
local VR_MISSION_GENERATION = tostring(AEA)

local function vrJson(value)
  local kind=type(value)
  if kind=="nil" then return "null" end
  if kind=="boolean" then return value and "true" or "false" end
  if kind=="number" then return tostring(value) end
  if kind=="string" then return vrJsonString(value) end
  if kind~="table" then return "null" end
  local count,maxIndex=0,0
  local isArray=true
  for k,_ in pairs(value) do
    count=count+1
    if type(k)~="number" or k<1 or k%1~=0 then isArray=false else maxIndex=math.max(maxIndex,k) end
  end
  local out={}
  if isArray and count==maxIndex then
    for i=1,maxIndex do out[#out+1]=vrJson(value[i]) end
    return "["..table.concat(out,",").."]"
  end
  for k,v in pairs(value) do
    if type(k)=="string" then out[#out+1]=vrJsonString(k)..":"..vrJson(v) end
  end
  return "{"..table.concat(out,",").."}"
end

local function vrFindPlayer(playerName,slotUnit)
  if type(playerName)~="string" or playerName=="" then return nil end
  if type(slotUnit)=="string" and slotUnit:sub(1,#NAME_PREFIX)==NAME_PREFIX then
    local unit=Unit.getByName(slotUnit)
    if not safeExists(unit) then return nil,nil,"Growler slot is not active in the mission yet" end
    local ok,name=pcall(function() return unit:getPlayerName() end)
    if not ok or name~=playerName then return nil,nil,"Growler slot pilot does not match the authenticated player" end
    return unit,ensureJammerState(unit)
  elseif slotUnit then
    return nil,nil,"Occupied slot unit must be named with the [EA-18G] prefix"
  end
  for unitName,st in pairs(AEA.jammers) do
    local unit=Unit.getByName(unitName)
    if safeExists(unit) then
      local ok,name=pcall(function() return unit:getPlayerName() end)
      if ok and name==playerName and string.sub(unitName,1,#NAME_PREFIX)==NAME_PREFIX then
        return unit,ensureJammerState(unit)
      end
    end
  end
  return nil
end

-- UI discovery stays independent of TX state; range limits affect exports only.
local function vrSystemCategory(gm)
  local units=gm.units or {gm.bestUnit}
  local sam,short,ewr=false,false,false
  local function attr(u,name)
    local valid,value=pcall(function() return u:hasAttribute(name) end)
    return valid and value==true
  end
  for _,u in ipairs(units) do
    local ship,category=pcall(function() return u:getGroup():getCategory() end)
    if ship and Group and Group.Category and category==Group.Category.SHIP then return "SEA" end
    local named,tn=pcall(function() return u:getTypeName() end)
    tn=named and string.upper(tostring(tn)) or ""
    local isShort=attr(u,"SR SAM") or attr(u,"AAA")
    for _,family in ipairs({"TOR ","TOR9","OSA ","OSA9","PANTSIR","TUNGUSKA","SHILKA","ZSU-23","ROLAND","RAPIER","CROTALE","AVENGER","SA-15","SA-19","SA-22"}) do
      if tn:find(family,1,true) then isShort=true end
    end
    if isShort then short=true end
    if attr(u,"MR SAM") or attr(u,"LR SAM") then sam=true end
    for _,family in ipairs({"PATRIOT","S-300","S-400","BUK","KUB","HAWK","NASAMS","SA-6","SA-10","SA-11","SA-20","SA-21"}) do
      if tn:find(family,1,true) then sam=true end
    end
    if not isShort and (attr(u,"SAM TR") or attr(u,"SAM STR")) then sam=true end
    if attr(u,"EWR") then ewr=true end
  end
  if sam then return "SAM" end
  if short then return "SHORAD" end
  if ewr then return "EWR" end
  return "OTHER"
end
-- Exact DCS HARM/ALIC IDs, not the legacy RWR detection/priority values.
-- Reference: Scripts/Aircrafts/_Common/Cockpit/AN_ALR_HarmIDs.lua;
-- 1L13/55G6 IDs are documented in the Hornet manual ALIC appendix.
local vrHarmIds={
  ["1L13 EWR"]=101,
  ["2S6 Tunguska"]=120,
  ["55G6 EWR"]=102,
  ["ALBATROS"]=322,
  ["BDK-775"]=321,
  ["CHAP_IRISTSLM_STR"]=135,
  ["CHAP_PantsirS1"]=134,
  ["CHAP_Project22160"]=414,
  ["CHAP_Project22160_TorM2KM"]=415,
  ["CHAP_TorM2"]=132,
  ["CVN_71"]=403,
  ["CVN_72"]=404,
  ["CVN_73"]=405,
  ["CVN_75"]=413,
  ["CV_1143_5"]=320,
  ["CastleClass_01"]=309,
  ["Dog Ear radar"]=109,
  ["Gepard"]=207,
  ["HQ-7_LN_SP"]=127,
  ["HQ-7_STR_SP"]=128,
  ["Hawk cwar"]=206,
  ["Hawk sr"]=203,
  ["Hawk tr"]=204,
  ["KUZNECOW"]=301,
  ["Kub 1S91 str"]=108,
  ["LHA_Tarawa"]=407,
  ["La_Combattante_II"]=416,
  ["MOLNIYA"]=312,
  ["MOSCOW"]=303,
  ["NASAMS_Radar_MPQ64F1"]=209,
  ["NEUSTRASH"]=319,
  ["Osa 9A33 ln"]=117,
  ["PERRY"]=401,
  ["PIOTR"]=313,
  ["Patriot str"]=202,
  ["REZKY"]=309,
  ["RLS_19J6"]=130,
  ["RPC_5N62V"]=129,
  ["Roland ADS"]=201,
  ["Roland Radar"]=205,
  ["S-300PS 40B6M tr"]=110,
  ["S-300PS 40B6MD sr"]=103,
  ["S-300PS 40B6MD sr_19J6"]=130,
  ["S-300PS 5H63C 30H6_tr"]=110,
  ["S-300PS 64H6E sr"]=104,
  ["SA-11 Buk LN 9A310M1"]=115,
  ["SA-11 Buk SR 9S18M1"]=107,
  ["SNR_75V"]=126,
  ["SON_9"]=131,
  ["Stennis"]=406,
  ["Strela-10M3"]=118,
  ["TICONDEROG"]=315,
  ["Tor 9A331"]=119,
  ["Type_052B"]=409,
  ["Type_052C"]=410,
  ["Type_054A"]=411,
  ["Type_071"]=408,
  ["USS_Arleigh_Burke_IIa"]=412,
  ["VINSON"]=402,
  ["Vulcan"]=208,
  ["ZSU-23-4 Shilka"]=121,
  ["leander-gun-achilles"]=309,
  ["leander-gun-andromeda"]=309,
  ["leander-gun-ariadne"]=309,
  ["leander-gun-condell"]=309,
  ["leander-gun-lynch"]=309,
  ["p-19 s-125 sr"]=122,
  ["rapier_fsa_blindfire_radar"]=124,
  ["rapier_fsa_launcher"]=125,
  ["snr s-125 tr"]=123,
}
-- Emitter names from ED's RWR/ALIC appendices, separate from command identities.
-- A battery's search and tracking radars must not collapse to one SAM family.
local vrHarmDesignations={
  [101]="Box Spring",[102]="Tall Rack",[103]="Clam Shell",[104]="Big Bird",
  [107]="Snow Drift",[108]="Straight Flush",[109]="Dog Ear",[110]="Flap Lid",[115]="Fire Dome",
  [117]="Land Roll",[118]="Strela-10",[119]="Tor 9A331",[120]="Hot Shot",[121]="Gun Dish",
  [122]="Flat Face B",[123]="Low Blow",[124]="Blindfire",[125]="Rapier FSA",[126]="Fan Song",
  [127]="HQ-7 Fire Control",[128]="HQ-7 Search",[129]="Square Pair",[130]="Tin Shield",[131]="SON-9",
  [132]="Tor-M2",[134]="Pantsir-S1",[135]="IRIS-T SLM",
  [201]="Roland Domino",[202]="Patriot MPQ-53",[203]="Hawk MPQ-50",[204]="Hawk MPQ-46",[205]="Roland MPDR-16",
  [206]="Hawk MPQ-55",[207]="Gepard Radar",[208]="Vulcan VPS-2",[209]="Sentinel",
}
local function vrSystemDesignation(unit)
  local ok,name=pcall(function() return unit:getTypeName() end)
  if not ok or type(name)~="string" or name=="" then
    ok,name=pcall(function() return unit:getDesc().typeName end)
  end
  if ok and type(name)=="string" then
    local designation=vrHarmDesignations[vrHarmIds[name]]
    if designation then return designation end
  end
  local described,display=pcall(function() return unit:getDesc().displayName end)
  if described and type(display)=="string" and display~="" then return display end
  return ok and type(name)=="string" and name~="" and name or "UNKNOWN"
end
local function vrHarmCodes(gm)
  local units=gm.units or {gm.bestUnit}
  local found,codes={},{}
  for _,u in ipairs(units) do
    if safeExists(u) then
      local valid,name=pcall(function() return u:getTypeName() end)
      if not valid or type(name)~="string" then
        valid,name=pcall(function() return u:getDesc().typeName end)
      end
      local code=valid and vrHarmIds[name] or nil
      if code and not found[code] then found[code]=true; codes[#codes+1]=code end
    end
  end
  table.sort(codes)
  for i,code in ipairs(codes) do codes[i]=tostring(code) end
  return table.concat(codes,"/")
end
vrRadarLabel=function(emitter)
  -- Labels describe the emitter; mission editor names remain opaque identities.
  return vrSystemDesignation(emitter)
end

local function vrUiTargets(unit,st)
  local out={}
  local own=unit:getPoint()
  for _,emitter in ipairs(scanEmitters(enemySideOf(unit))) do
    pcall(function()
      if not radarAvailable(emitter) or emitter:getCoalition()~=enemySideOf(unit) then return end
      local point=emitter:getPoint()
      local range=math.sqrt((own.x-point.x)^2+(own.z-point.z)^2)/1852
      if range~=range or range<0 or range>100 or not hasLOS(own,point) then return end
      local name=emitter:getName()
      if type(name)~="string" or name=="" then return end
      local target={targetName=name,parentGroup=emitter:getGroup():getName(),
        units={emitter},bestUnit=emitter,minRangeNm=range}
      target.uiCategory=vrSystemCategory(target)
      target.uiHarmCodes=vrHarmCodes(target)
      target.uiDisplayName=vrRadarLabel(emitter)
      out[name]=target
    end)
  end
  return out
end

local function vrResult(ok,message)
  return vrJson({ok=ok==true,message=tostring(message or ""),missionVersion=VR_MISSION_VERSION})
end

-- F10 visibility is independent of the legacy RWR message/feed system.
local vrF10NextId=70000000
local function vrClearF10(st)
  for _,marker in pairs(st.vrF10Markers or {}) do pcall(trigger.action.removeMark,marker.id) end
  st.vrF10Markers={}
end
local function vrRefreshF10(unit,st)
  local ok,player=pcall(function() return unit:getPlayerName() end)
  if not st.vrF10Enabled or not safeExists(unit) or not ok or player~=st.vrF10Owner then
    st.vrF10Enabled=false; vrClearF10(st); return
  end
  local okGroup,groupId=pcall(function() return unit:getGroup():getID() end)
  if not okGroup or type(groupId)~="number" then vrClearF10(st); return end
  local visible={}
  st.vrF10Markers=st.vrF10Markers or {}
  for name,group in pairs(vrUiTargets(unit,st)) do
    local valid,point=pcall(function() return group.bestUnit:getPoint() end)
    if valid and type(point)=="table" and type(point.x)=="number" and type(point.z)=="number" and
        point.x==point.x and point.z==point.z and math.abs(point.x)<1e9 and math.abs(point.z)<1e9 then
      visible[name]=true
      local marker=st.vrF10Markers[name]
      if not marker then
        vrF10NextId=vrF10NextId+1
        marker={id=vrF10NextId}; st.vrF10Markers[name]=marker
      end
      local label="[AEA] "..tostring(group.uiDisplayName)
      if marker.groupId~=groupId or marker.label~=label or not marker.point or
          math.abs(marker.point.x-point.x)+math.abs(marker.point.z-point.z)>1 then
        pcall(trigger.action.removeMark,marker.id)
        local marked=pcall(trigger.action.markToGroup,marker.id,label,point,groupId,true,"")
        if marked then marker.point=point; marker.groupId=groupId; marker.label=label end
      end
    end
  end
  for name,marker in pairs(st.vrF10Markers) do
    if not visible[name] then pcall(trigger.action.removeMark,marker.id); st.vrF10Markers[name]=nil end
  end
end
local function vrServiceF10(_,now)
  for unitName,st in pairs(AEA.jammers) do
    if st.vrF10Enabled or next(st.vrF10Markers or {}) then
      local unit=Unit.getByName(unitName)
      if safeExists(unit) then
        local ok=pcall(vrRefreshF10,unit,st)
        if not ok then vrClearF10(st) end
      else st.vrF10Enabled=false; vrClearF10(st) end
    end
  end
  return now+2
end
if type(timer.scheduleFunction)=="function" then timer.scheduleFunction(vrServiceF10,nil,timer.getTime()+2) end

-- Passive local AoA tracker. Truth is used only by the synthetic receiver and
-- the existing radar identity mapping. The estimator accepts bearings only.
-- Keep this in the deployed single-file mission script (Lua 5.1 sandbox).
local vrTracks={seed=17321,nextId=0,maxTracks=32,historySeconds=180,maxLooks=24,
  -- HTS-style gameplay calibration. Values describe this synthetic receiver.
  tuning={lookInterval=2,baselineM=250,crossingDeg=.5,noiseDeg=.025,biasDeg=.005,
    sigmaDeg=.035,initialNoiseDeg=.20,initialSigmaDeg=.25,analysisSeconds=12,
    biasFloorDeg=.01,positionFloorM=25,effectiveLooks=12,precisionGeometryDeg=5,
    localTimes={6,20,90,150,900},cooperativeTimes={4,8,24,75,150},
    tdoa=true,tdoaSigmaM=50,tdoaBiasM=10}}
function vrTracks.random()
  -- Private RNG: passive sensing must never consume gameplay's random rolls.
  vrTracks.seed=(vrTracks.seed*16807)%2147483647
  return vrTracks.seed/2147483647
end
function vrTracks.noise()
  return math.sqrt(-2*math.log(math.max(1e-9,vrTracks.random())))*math.cos(2*math.pi*vrTracks.random())
end
function vrTracks.wrap(angle)
  return math.atan2(math.sin(angle),math.cos(angle))
end
function vrTracks.finite(value)
  return type(value)=="number" and value==value and math.abs(value)<1e10
end
function vrTracks.measurementSigma(track)
  local fraction=math.exp(-(track.localSeconds or 0)/vrTracks.tuning.analysisSeconds)
  return vrTracks.tuning.noiseDeg+(vrTracks.tuning.initialNoiseDeg-vrTracks.tuning.noiseDeg)*fraction,
    vrTracks.tuning.sigmaDeg+(vrTracks.tuning.initialSigmaDeg-vrTracks.tuning.sigmaDeg)*fraction
end
function vrTracks.fit(looks,differences)
  if #looks<2 then return nil end
  local best,bestCount,bestError=nil,0,math.huge
  local geometry=0
  local candidates={}
  -- Bounded pair consensus prevents a single bad intersection seeding a fix.
  for i=1,#looks-1 do
    local a=looks[i]
    for j=i+1,#looks do
      local b=looks[j]
      local dn,de=b.n-a.n,b.e-a.e
      local cross=math.sin(b.angle-a.angle)
      local crossing=math.asin(math.abs(cross))
      if dn*dn+de*de>=vrTracks.tuning.baselineM^2 and crossing>=math.rad(vrTracks.tuning.crossingDeg) then
        local ra=(dn*math.sin(b.angle)-de*math.cos(b.angle))/cross
        local rb=(dn*math.sin(a.angle)-de*math.cos(a.angle))/cross
        if ra>100 and rb>100 and ra<370400 and rb<370400 then
          candidates[#candidates+1]={n=a.n+ra*math.cos(a.angle),e=a.e+ra*math.sin(a.angle)}
        end
      end
    end
  end
  -- Spread a fixed consensus budget over the available pairs. This bounds
  -- angular scoring even when every receiver/track gets a new look together.
  local limit=math.min(48,#candidates)
  for index=1,limit do
    local offset=limit>1 and math.floor((index-1)*(#candidates-1)/(limit-1))+1 or 1
    local candidate=candidates[offset]
    local count,err=0,0
    for _,look in ipairs(looks) do
      local residual=math.abs(vrTracks.wrap(look.angle-math.atan2(candidate.e-look.e,candidate.n-look.n)))
      if residual<3*look.sigma then count=count+1; err=err+residual^2 end
    end
    if count>bestCount or (count==bestCount and err<bestError) then
      best={n=candidate.n,e=candidate.e}; bestCount=count; bestError=err
    end
  end
  if not best or bestCount<math.max(2,math.ceil(#looks*.7)) then return nil end
  local nn,ne,ee,chi,count=0,0,0,0,0
  local useful={}
  local timingCount=0
  for iteration=1,6 do
    nn,ne,ee,chi,count=0,0,0,0,0
    timingCount=0
    local bn,be=0,0
    for _,look in ipairs(looks) do
      local dn,de=best.n-look.n,best.e-look.e
      local r2=dn*dn+de*de
      if r2<100^2 or r2>370400^2 then return nil end
      local residual=vrTracks.wrap(look.angle-math.atan2(de,dn))
      if math.abs(residual)<=3*look.sigma then
        local hn,he=-de/r2,dn/r2
        local w=1/look.sigma^2
        nn=nn+w*hn*hn; ne=ne+w*hn*he; ee=ee+w*he*he
        bn=bn+w*hn*residual; be=be+w*he*residual
        chi=chi+w*residual^2; count=count+1
        if iteration==6 then useful[#useful+1]=look end
      end
    end
    for _,measurement in ipairs(differences or {}) do
      local an,ae=best.n-measurement.a.n,best.e-measurement.a.e
      local bnorth,beast=best.n-measurement.b.n,best.e-measurement.b.e
      local ra,rb=math.sqrt(an*an+ae*ae),math.sqrt(bnorth*bnorth+beast*beast)
      if ra>100 and rb>100 then
        local residual=measurement.difference-(ra-rb)
        local hn,he=an/ra-bnorth/rb,ae/ra-beast/rb
        local determinant=nn*ee-ne*ne
        local predicted=determinant>1e-24 and (ee*hn*hn-2*ne*hn*he+nn*he*he)/determinant or 0
        if math.abs(residual)<=3*math.sqrt(measurement.sigma^2+math.max(0,predicted)) then
          local w=1/measurement.sigma^2
          nn=nn+w*hn*hn; ne=ne+w*hn*he; ee=ee+w*he*he
          bn=bn+w*hn*residual; be=be+w*he*residual
          timingCount=timingCount+1
        end
      end
    end
    local determinant=nn*ee-ne*ne
    if count<2 or determinant<=1e-24 then return nil end
    if iteration<6 then
      local dn,de=(ee*bn-ne*be)/determinant,(nn*be-ne*bn)/determinant
      if not vrTracks.finite(dn) or not vrTracks.finite(de) or dn*dn+de*de>100000^2 then return nil end
      best.n=best.n+dn; best.e=best.e+de
    end
  end
  if count<math.max(2,math.ceil(#looks*.7)) then return nil end
  local latest=looks[#looks]
  if math.abs(vrTracks.wrap(latest.angle-math.atan2(best.e-latest.e,best.n-latest.n)))>3*latest.sigma then return nil end
  -- Quality uses the widest accepted baseline, independent of which candidate
  -- happened to seed the same converged solution.
  for i=1,#useful-1 do
    for j=i+1,#useful do
      local a,b=useful[i],useful[j]
      if (a.n-b.n)^2+(a.e-b.e)^2>=vrTracks.tuning.baselineM^2 then
        geometry=math.max(geometry,math.asin(math.abs(math.sin(a.angle-b.angle))))
      end
    end
  end
  local determinant=nn*ee-ne*ne
  -- Bound the effective independent sample count. Add a persistent
  -- angular bias floor at estimated range, plus residual inconsistency.
  local inflation=math.max(1,count/vrTracks.tuning.effectiveLooks)*math.max(1,chi/math.max(1,count-2))
  local last=looks[#looks]
  local floor=((best.n-last.n)^2+(best.e-last.e)^2)*math.rad(vrTracks.tuning.biasFloorDeg)^2+vrTracks.tuning.positionFloorM^2
  best.nn=ee/determinant*inflation+floor
  best.ne=-ne/determinant*inflation
  best.ee=nn/determinant*inflation+floor
  best.geometry=math.deg(geometry); best.looks=count; best.tdoaCount=timingCount
  return best
end
function vrTracks.refit(track,now)
  while #(track.differences or {})>0 and now-track.differences[1].time>30 do table.remove(track.differences,1) end
  track.estimate=vrTracks.fit(track.looks,track.differences)
  track.fitTime=track.refitPreserveTime or now; track.refitPreserveTime=nil; track.needsFit=false
  if track.estimate and ((track.localSeconds or 0)>=vrTracks.tuning.localTimes[2] or
      ((track.cooperativeSeconds or 0)>=vrTracks.tuning.cooperativeTimes[2] and now-(track.cooperativeAt or -100)<=6)) then
    track.positionReady=true
  end
end
function vrTracks.observe(track,observation,deferFit)
  local sensor=observation.sensor or "LOCAL"
  track.sensors=track.sensors or {}
  track.lastLooks=track.lastLooks or {}
  local sensorCount,oldest,oldTime=0,nil,math.huge
  local ownSensor=track.localObservation and track.localObservation.sensor or "LOCAL"
  for key,sample in pairs(track.sensors) do
    sensorCount=sensorCount+1
    if key~=ownSensor and sample.time<oldTime then oldest=key; oldTime=sample.time end
  end
  if not track.sensors[sensor] and sensorCount>=4 and oldest then
    track.sensors[oldest]=nil; track.lastLooks[oldest]=nil
    if track.pairBias then track.pairBias[oldest]=nil; track.pairEpoch[oldest]=nil end
  end
  local previous=track.sensors[sensor]
  if previous and previous.epoch==observation.epoch and previous.time>=observation.time then return end
  if previous and previous.epoch~=observation.epoch then previous=nil; track.lastLooks[sensor]=nil end
  if observation.time-(track.lastObserved or observation.time)>15 then
    track.localSeconds=0; track.localWallSeconds=0; track.cooperativeSeconds=0
  end
  if observation.source~="REMOTE" then
    track.bearing=observation; track.localObservation=observation
    local delta=previous and observation.time-previous.time or 0
    track.localWallSeconds=(track.localWallSeconds or 0)+(delta<=6 and delta or 0)
    track.localSeconds=(track.localSeconds or 0)+(delta<=6 and delta or 0)*(observation.effort or 1)
  elseif not track.bearing then track.bearing=observation end
  track.sensors[sensor]=observation
  track.lastObserved=math.max(track.lastObserved or observation.time,observation.time)
  track.looks=track.looks or {}
  if track.estimate then
    local residual=vrTracks.wrap(observation.angle-math.atan2(track.estimate.e-observation.e,track.estimate.n-observation.n))
    track.inconsistent=math.abs(residual)>3*observation.sigma and (track.inconsistent or 0)+1 or 0
    -- Sustained inconsistency is observable motion/change, including while the
    -- receiver is stationary. Rebuild without consulting truth velocity.
    if track.inconsistent>=3 then
      track.rebuildEpoch=(track.rebuildEpoch or 0)+1
      if track.qualifiedLocation then track.relocationAt=observation.time end
      track.estimate=nil; track.looks={}; track.lastLooks={}; track.differences={}; track.inconsistent=0; track.positionReady=false
    end
  end
  local looks=track.looks
  while #looks>0 and observation.time-looks[1].time>vrTracks.historySeconds do table.remove(looks,1) end
  local last=track.lastLooks[sensor]
  if #looks==0 then last=nil end
  -- Repeated stationary samples update freshness, never independent geometry.
  if (observation.effort or 1)>0 and (not last or (observation.time-last.time>=vrTracks.tuning.lookInterval and
      (observation.n-last.n)^2+(observation.e-last.e)^2>=vrTracks.tuning.baselineM^2)) then
    track.refitPreserveTime=nil
    looks[#looks+1]=observation
    track.lastLooks[sensor]=observation
    if #looks>vrTracks.maxLooks then
      -- Keep the oldest/newest rays and thin the most crowded interior look.
      -- Fast sampling must preserve the long baseline needed for precision.
      local removeIndex,spacing=2,math.huge
      for i=2,#looks-1 do
        local before,after=looks[i-1],looks[i+1]
        local distance=(after.n-before.n)^2+(after.e-before.e)^2
        if distance<spacing then removeIndex=i; spacing=distance end
      end
      table.remove(looks,removeIndex)
    end
    track.needsFit=true
    if not deferFit then vrTracks.refit(track,observation.time) end
  end
end
-- ESM processing controls belong to the current receiver identity, independently
-- of jammer picks, transmission and the HSD's friendly display layers.
local vrEsm={nextRequest=0,nextReceiver=0}
-- Explicit mission-only test fixture. It never grants player command access
-- to an AI aircraft; vrFindPlayer continues to require the actual occupant.
function vrEsm.testReceiver(unit)
  local cfg=GROWLER_ESM_TEST
  if type(cfg)~="table" or cfg.version~=1 or cfg.enabled~=true or type(cfg.unitName)~="string" or type(cfg.ownerName)~="string" or
      cfg.unitName:sub(1,#NAME_PREFIX)~=NAME_PREFIX or cfg.ownerName:sub(1,#NAME_PREFIX)~=NAME_PREFIX or
      not safeExists(unit) or unit:getName()~=cfg.unitName or
      (unit:getPlayerName()~=nil and unit:getPlayerName()~="") or cfg.unitName==cfg.ownerName then return false end
  local owner=Unit.getByName(cfg.ownerName)
  return safeExists(owner) and owner:isActive() and owner:getLife()>0 and
    type(owner:getPlayerName())=="string" and owner:getPlayerName()~="" and
    owner:getCoalition()==unit:getCoalition() and vrTracks.flight(cfg.ownerName) and
    vrTracks.flight(cfg.ownerName)==vrTracks.flight(cfg.unitName)
end
function vrEsm.pilot(unit)
  local pilot=unit:getPlayerName()
  if type(pilot)=="string" and pilot~="" then return pilot end
  if vrEsm.testReceiver(unit) then return "SIMULATED ESM RECEIVER" end
end
function vrEsm.defaults()
  return {task="BALANCED",plan="ALL",watch={},goal=4,sharing="FLIGHT",fixMode="AUTO",
    assist="AUTO",sector="ALL",heading=0,focusSlots={},choicesPage=1,
    alerts="FOCUSED",sound="OFF",autoRelease="OFF",eventsPage=0}
end
function vrEsm.ensure(unit,st,now)
  local identity=tostring(unit:getID()).."/"..tostring(vrEsm.pilot(unit)).."/"..tostring(unit:getCoalition())
  if not st.esm or st.esm.identity~=identity or now<st.esm.time then
    vrEsm.nextReceiver=vrEsm.nextReceiver+1
    st.esm={identity=identity,time=now,tracks={},bias=math.rad(vrTracks.tuning.biasDeg)*vrTracks.noise(),
      settings=vrEsm.defaults(),side=unit:getCoalition(),declined={},jobs={},events={},eventSeq=0,
      eventEpoch=VR_MISSION_GENERATION.."/"..vrEsm.nextReceiver,completed={}}
  end
  st.esm.settings=st.esm.settings or vrEsm.defaults()
  st.esm.declined=st.esm.declined or {}
  return st.esm
end
function vrEsm.live(st)
  local u=st and Unit.getByName(st.unitName)
  if not safeExists(u) then return false end
  local ok,value=pcall(function()
    local pilot=vrEsm.pilot(u)
    return u:isActive() and u:getLife()>0 and type(pilot)=="string" and pilot~="" and
      st.esm and st.esm.identity==tostring(u:getID()).."/"..pilot.."/"..tostring(u:getCoalition())
  end)
  return ok and value
end
function vrEsm.sameFlight(a,b)
  return a~=b and vrEsm.live(a) and vrEsm.live(b) and a.esm.side==b.esm.side and
    vrTracks.flight(a.unitName) and vrTracks.flight(a.unitName)==vrTracks.flight(b.unitName)
end
function vrEsm.validRequest(owner,now,id)
  if not owner or not owner.esm or not vrEsm.live(owner) or owner.esm.settings.sharing~="FLIGHT" then return nil end
  for _,r in pairs(owner.esm.jobs or {}) do
    local track=owner.esm.tracks[r.target]
    local sameObject,liveObject=pcall(function()
      return track and Unit.getByName(r.target)==r.object and tostring(r.object:getID())==r.unitId
    end)
    if sameObject and liveObject and r.kind=="OWN" and (not id or r.id==id) and now>=r.at and now-r.at<=300 and
        r.identity==owner.esm.identity and track and track.id==r.trackId and
        track.object==r.object and track.unitId==r.unitId then return r end
  end
end
function vrEsm.incoming(st,now)
  local list={}
  if not st.esm or st.esm.settings.sharing~="FLIGHT" then return list end
  for _,owner in pairs(AEA.jammers) do
    if vrEsm.sameFlight(st,owner) then
      for _,job in pairs(owner.esm.jobs or {}) do
        local r=vrEsm.validRequest(owner,now,job.id)
        if r and not st.esm.declined[r.id] then list[#list+1]={owner=owner,request=r} end
      end
    end
  end
  table.sort(list,function(a,b) return a.request.at==b.request.at and a.request.id<b.request.id or a.request.at<b.request.at end)
  return list
end
function vrEsm.accepted(st,now)
  for _,job in pairs(st.esm and st.esm.jobs or {}) do
    local owner=job.kind=="PARTNER" and AEA.jammers[job.owner]
    local r=owner and vrEsm.validRequest(owner,now,job.id)
    if r and vrEsm.sameFlight(st,owner) then return {owner=owner,request=r} end
  end
end
function vrEsm.assist(st,now)
  local receiver=st.esm
  receiver.jobs=receiver.jobs or {}
  local testUnit=Unit.getByName(st.unitName)
  if vrEsm.testReceiver(testUnit) and GROWLER_ESM_TEST.busy==true then
    receiver.jobs={
      [1]={kind="BUSY",id="TEST1",target="TEST RESERVED 1"},
      [2]={kind="BUSY",id="TEST2",target="TEST RESERVED 2"}}
    return
  end
  for slot,job in pairs(receiver.jobs) do
    local valid=job.kind=="OWN" and vrEsm.validRequest(st,now,job.id)
    if job.kind=="PARTNER" then
      local owner=AEA.jammers[job.owner]
      valid=owner and vrEsm.sameFlight(st,owner) and vrEsm.validRequest(owner,now,job.id)
    end
    if receiver.settings.sharing~="FLIGHT" or not valid then receiver.jobs[slot]=nil end
  end
  for id,ownerName in pairs(receiver.declined) do
    if not vrEsm.validRequest(AEA.jammers[ownerName],now,id) then receiver.declined[id]=nil end
  end
  for _,entry in ipairs(vrEsm.incoming(st,now)) do
    local present=false
    for _,job in pairs(receiver.jobs) do
      if job.id==entry.request.id or job.target==entry.request.target then present=true end
    end
    local slot=not receiver.jobs[1] and 1 or not receiver.jobs[2] and 2
    if not present and slot then
      local r=entry.request
      receiver.jobs[slot]={kind="PARTNER",id=r.id,target=r.target,owner=entry.owner.unitName,
        object=r.object,unitId=r.unitId,at=r.at,goal=r.goal}
    end
  end
end
function vrEsm.timingPair(st,peer,target,now)
  for _,pair in ipairs({{st,peer},{peer,st}}) do
    for _,job in pairs(pair[1].esm.jobs or {}) do
      local r=vrEsm.validRequest(pair[1],now,job.id)
      if r and r.target==target then
        for _,accepted in pairs(pair[2].esm.jobs or {}) do
          if accepted.kind=="PARTNER" and accepted.id==r.id and accepted.owner==pair[1].unitName then return true end
          local mutual=accepted.kind=="OWN" and vrEsm.validRequest(pair[2],now,accepted.id)
          if mutual and mutual.target==target and mutual.unitId==r.unitId and mutual.object==r.object then return true end
        end
      end
    end
  end
  return false
end
function vrEsm.focus(receiver)
  return receiver.settings.focus and receiver.tracks[receiver.settings.focus]
end
function vrEsm.weights(unit,st,ordered,now)
  local receiver,cfg=st.esm,st.esm.settings
  local limit=cfg.task=="WIDE" and 10 or cfg.task=="FOCUS" and 2 or 5
  local rate=cfg.task=="WIDE" and .75 or cfg.task=="FOCUS" and 2 or 1
  local heading=0
  pcall(function() local p=unit:getPosition(); heading=math.atan2(p.x.z,p.x.x) end)
  for _,entry in ipairs(ordered) do
    local track=receiver.tracks[entry.name]
    local priority=0
    for _,job in pairs(receiver.jobs or {}) do if job.target==entry.name then priority=100 end end
    local focused=false
    for _,name in pairs(cfg.focusSlots) do if name==entry.name then focused=true; priority=math.max(priority,80) end end
    local category=entry.target.uiCategory
    local preferred=cfg.plan=="ALL" or cfg.plan==category
    if cfg.plan=="CUSTOM" then preferred=cfg.watch[entry.target.bestUnit:getTypeName()]==true end
    if preferred then priority=priority+4 end
    if cfg.sector~="ALL" and track and track.bearing then
      local direction=cfg.sector=="FORWARD" and heading or math.rad(cfg.heading)
      if math.abs(vrTracks.wrap(track.bearing.angle-direction))<=math.rad(45) then priority=priority+2 end
    end
    entry.priority=priority
    entry.selectable=cfg.task~="FOCUS" or focused or priority>=100
  end
  table.sort(ordered,function(a,b)
    if a.priority~=b.priority then return a.priority>b.priority end
    if a.target.minRangeNm~=b.target.minRangeNm then return a.target.minRangeNm<b.target.minRangeNm end
    return a.name<b.name
  end)
  local active=0
  for _,entry in ipairs(ordered) do
    entry.effort=0
    if active<limit and entry.selectable then active=active+1; entry.effort=rate end
  end
  receiver.activeCount=active; receiver.capacity=limit; receiver.rate=rate
  receiver.workload=math.ceil(active/limit*100); receiver.contactCount=#ordered
end
function vrEsm.pairAllowed(st,peer,targetName,now)
  return st.esm.settings.sharing=="FLIGHT" and peer.esm.settings.sharing=="FLIGHT"
end
function vrTracks.receiver(unit,st,now)
  vrEsm.ensure(unit,st,now)
  vrEsm.assist(st,now)
  local receiver=st.esm
  receiver.time=now
  receiver.heading=getHeadingDeg(unit)
  local own=unit:getPoint()
  local eligible=vrUiTargets(unit,st)
  local ordered={}
  for name,target in pairs(eligible) do ordered[#ordered+1]={name=name,target=target} end
  local assisted=vrEsm.accepted(st,now)
  local requested=vrEsm.validRequest(st,now)
  local priority=assisted and assisted.request.target or requested and requested.target or receiver.settings.focus
  table.sort(ordered,function(a,b)
    if (a.name==priority)~=(b.name==priority) then return a.name==priority end
    local ap,bp=(st.manualTargets or {})[a.name],(st.manualTargets or {})[b.name]
    if (ap==true)~=(bp==true) then return ap==true end
    if a.target.minRangeNm~=b.target.minRangeNm then return a.target.minRangeNm<b.target.minRangeNm end
    return a.name<b.name
  end)
  -- The original balanced profile keeps its calibration for up to eight
  -- simultaneous tracks. Priorities share that bounded processing budget.
  while #ordered>vrTracks.maxTracks do table.remove(ordered) end
  vrEsm.weights(unit,st,ordered,now)
  for name,track in pairs(receiver.tracks) do
    if now-track.lastObserved>600 and not track.held then receiver.tracks[name]=nil end
  end
  local size=0
  for _ in pairs(receiver.tracks) do size=size+1 end
  for index,entry in ipairs(ordered) do
    if index>vrTracks.maxTracks then break end
    pcall(function()
      local emitter=entry.target.bestUnit
      -- A jammer-owned dark emitter remains selectable but emits no evidence.
      if emitter:getRadar()~=true then return end
      local id=tostring(emitter:getID())
      local track=receiver.tracks[entry.name]
      if track and (track.unitId~=id or track.object~=emitter) then
        receiver.tracks[entry.name]=nil; size=size-1; track=nil
      end
      if not track then
        if size>=vrTracks.maxTracks then
          local oldest,oldTime=nil,now
          for name,candidate in pairs(receiver.tracks) do
            if not candidate.held and name~=receiver.settings.focus and not (st.manualTargets or {})[name] and candidate.lastObserved<oldTime then
              oldest=name; oldTime=candidate.lastObserved
            end
          end
          if not oldest then return end
          receiver.tracks[oldest]=nil; size=size-1
        end
        vrTracks.nextId=vrTracks.nextId+1
        track={id="T"..vrTracks.nextId,unitId=id,object=emitter,firstSeen=now,
          displayName=entry.target.uiDisplayName,category=entry.target.uiCategory,typeName=emitter:getTypeName(),
          bias=math.rad(vrTracks.tuning.biasDeg)*vrTracks.noise(),looks={}}
        receiver.tracks[entry.name]=track; size=size+1
      end
      local target=emitter:getPoint()
      track.effort=entry.effort
      track.revisit=entry.effort>0 and 2 or 0
      local noise,sigma=vrTracks.measurementSigma(track)
      local angle=math.atan2(target.z-own.z,target.x-own.x)+receiver.bias+track.bias+math.rad(noise)*vrTracks.noise()
      vrTracks.observe(track,{n=own.x,e=own.z,angle=vrTracks.wrap(angle),sigma=math.rad(sigma),
        time=now,sensor=st.unitName,epoch=receiver.identity,effort=entry.effort},true)
    end)
  end
end
function vrTracks.flight(name)
  local flight=tostring(name):sub(#NAME_PREFIX+1):match("^%s*(%d+)%-[1-4]%s*$")
  return flight and flight:gsub("^0+","")
end
function vrTracks.fuse(now)
  -- Server-authoritative FLIGHT participation is independent of HSD layers.
  for name,st in pairs(AEA.jammers) do
    local receiver=st.esm
    local flight=vrTracks.flight(name)
    if receiver and receiver.time==now and flight then
      for peerName,peer in pairs(AEA.jammers) do
        local remote=peer.esm
        if peerName~=name and vrTracks.flight(peerName)==flight and remote and remote.time==now and
            remote.side==receiver.side then
          for targetName,track in pairs(receiver.tracks) do
            local other=remote.tracks[targetName]
            local a,b=track.localObservation,other and other.localObservation
            if a and b and a.time==now and b.time==now and (track.effort or 0)>0 and (other.effort or 0)>0 and track.cooperativeAt~=now and
                track.unitId==other.unitId and track.object==other.object and vrEsm.pairAllowed(st,peer,targetName,now) then
              local separation=math.sqrt((a.n-b.n)^2+(a.e-b.e)^2)
              local crossing=math.abs(math.deg(vrTracks.wrap(a.angle-b.angle)))
              if separation>=15*1852 and separation<=60*1852 and crossing>=30 and crossing<=120 then
                local observation={}
                for key,value in pairs(b) do observation[key]=value end
                observation.source="REMOTE"
                vrTracks.observe(track,observation,true)
                local delta=track.cooperativeAt and now-track.cooperativeAt or 0
                track.cooperativeSeconds=(track.cooperativeSeconds or 0)+(delta<=6 and delta or 0)*math.min(track.effort or 1,other.effort or 1)
                track.cooperativeAt=now
                if vrTracks.tuning.tdoa and vrEsm.timingPair(st,peer,targetName,now) then
                  -- Synthetic correlated emission timing. Only noisy range
                  -- difference and receiver states enter the estimator.
                  local ok,truth=pcall(function() return track.object:getPoint() end)
                  if ok then
                    track.pairBias=track.pairBias or {}
                    track.pairEpoch=track.pairEpoch or {}
                    if track.pairEpoch[peerName]~=remote.identity then track.pairBias[peerName]=nil end
                    track.pairEpoch[peerName]=remote.identity
                    track.pairBias[peerName]=track.pairBias[peerName] or vrTracks.noise()*vrTracks.tuning.tdoaBiasM
                    local ra=math.sqrt((truth.x-a.n)^2+(truth.z-a.e)^2)
                    local rb=math.sqrt((truth.x-b.n)^2+(truth.z-b.e)^2)
                    local difference=ra-rb+track.pairBias[peerName]+vrTracks.noise()*vrTracks.tuning.tdoaSigmaM
                    track.differences=track.differences or {}
                    while #track.differences>0 and now-track.differences[1].time>30 do table.remove(track.differences,1) end
                    if math.abs(difference)<=separation+3*vrTracks.tuning.tdoaSigmaM then
                      track.tdoaAt=now
                      track.differences[#track.differences+1]={a=a,b=b,difference=difference,
                        sigma=vrTracks.tuning.tdoaSigmaM,time=now}
                      if #track.differences>8 then table.remove(track.differences,1) end
                      track.needsFit=true
                    end
                  end
                end
              end
            end
          end
        end
      end
    end
  end
end
function vrTracks.service(_,now)
  local cfg=GROWLER_ESM_TEST
  if type(cfg)=="table" and cfg.version==1 and type(cfg.unitName)=="string" and type(cfg.ownerName)=="string" then
    local unit=Unit.getByName(cfg.unitName)
    if vrEsm.testReceiver(unit) then
      local st=ensureJammerState(unit)
      st.xmit=false; st.manualTargets={}; st.manualOrder={}
    end
    cfg.status=function()
      local st=AEA.jammers[cfg.unitName]
      local parts={"SIMULATED receiver "..tostring(cfg.unitName),cfg.enabled and "ENABLED" or "DISABLED"}
      local used=0
      for slot,job in pairs(st and st.esm and st.esm.jobs or {}) do
        used=used+1; parts[#parts+1]="Slot "..slot..": "..job.kind.." / "..tostring(job.target)
      end
      parts[#parts+1]="Partner TDOA slots: "..used.." / 2"
      if cfg.lastRequestResult then parts[#parts+1]=cfg.lastRequestResult end
      return table.concat(parts,"\n")
    end
  end
  for name,st in pairs(AEA.jammers) do
    local unit=Unit.getByName(name)
    local ok,live=pcall(function()
      return safeExists(unit) and unit:isActive() and unit:getLife()>0 and
        type(vrEsm.pilot(unit))=="string" and vrEsm.pilot(unit)~="" and name:sub(1,#NAME_PREFIX)==NAME_PREFIX
    end)
    if ok and live then
      local sampled,err=pcall(vrTracks.receiver,unit,st,now)
      if sampled and st.esm then st.esm.side=unit:getCoalition() end
      if not sampled and env and env.warning then env.warning("[GrowlerAEA] ESM sample failed: "..tostring(err)) end
    else st.esm=nil end
  end
  if type(cfg)=="table" and cfg.requestSelected then
    cfg.requestSelected=nil
    local owner=AEA.jammers[cfg.ownerName]
    local peer=AEA.jammers[cfg.unitName]
    local unit=Unit.getByName(cfg.unitName)
    if not cfg.enabled then cfg.lastRequestResult="Partner is disabled"
    elseif not owner or not owner.esm then cfg.lastRequestResult="Pilot receiver is not active"
    elseif owner.esm.settings.sharing~="FLIGHT" then cfg.lastRequestResult="Enable FLIGHT sharing in ESM"
    elseif vrEsm.testReceiver(unit) and peer and peer.esm then
      local name=owner.esm.settings.focus
      local track=name and peer.esm.tracks[name]
      local slot=not peer.esm.jobs[1] and 1 or not peer.esm.jobs[2] and 2
      if track and slot then
        local ok,message=vrEsm.slot(unit,peer,"esm_tdoa"..slot,track.id,now)
        cfg.lastRequestResult=message
        if ok then vrEsm.assist(owner,now) end
      else cfg.lastRequestResult=track and "Partner has no free TDOA slot" or "Select a track that the partner can observe" end
    else cfg.lastRequestResult="Simulated receiver is not available" end
  end
  vrTracks.fuse(now)
  for _,st in pairs(AEA.jammers) do
    if st.esm then
      for _,track in pairs(st.esm.tracks) do if track.needsFit then vrTracks.refit(track,now) end end
    end
  end
  for _,st in pairs(AEA.jammers) do if st.esm then vrEsm.update(st,now) end end
  return now+2
end
function vrTracks.summary(track,now)
  local age=math.max(0,now-track.lastObserved)
  local contributors=0
  for _,observation in pairs(track.sensors or {}) do if now-observation.time<=6 then contributors=contributors+1 end end
  local cooperative=contributors>=2 and track.cooperativeAt and now-track.cooperativeAt<=6
  local elapsed=cooperative and (track.cooperativeSeconds or 0) or (track.localSeconds or 0)
  local times=cooperative and vrTracks.tuning.cooperativeTimes or vrTracks.tuning.localTimes
  local result={id=track.id,quality=elapsed>=times[1] and 1 or 0,age=math.floor(age),
    source=cooperative and "FUSED" or "LOCAL",contributors=contributors,
    tdoa=cooperative and track.tdoaAt and now-track.tdoaAt<=2 and track.estimate and (track.estimate.tdoaCount or 0)>0 or false,
    state=age>180 and "DORMANT" or age>15 and "STALE" or "FRESH",
    looks=#track.looks,bearing={northM=math.floor(track.bearing.n+.5),eastM=math.floor(track.bearing.e+.5),
      deg=math.floor((math.deg(track.bearing.angle)%360)*100+.5)/100}}
  local fit=track.estimate
  -- A fit ages from its last supporting baseline, even if a stationary
  -- receiver continues hearing the emitter. Ships get immediate process noise.
  if fit then
    local elapsed=math.max(0,now-(track.fitTime or now))
    local drift=track.category=="SEA" and elapsed*20 or math.max(0,elapsed-15)*5
    local nn,ne,ee=fit.nn+drift^2,fit.ne,fit.ee+drift^2
    local spread=math.sqrt((nn-ee)^2+4*ne^2)
    local major=math.sqrt(5.991*math.max(0,(nn+ee+spread)/2))
    local minor=math.sqrt(5.991*math.max(0,(nn+ee-spread)/2))
    if vrTracks.finite(major) and major<370400 then
      result.northM=math.floor(fit.n+.5); result.eastM=math.floor(fit.e+.5)
      result.ellipse={majorM=math.ceil(major),minorM=math.ceil(minor),headingDeg=math.deg(.5*math.atan2(2*ne,nn-ee))}
      result.geometry=math.floor(fit.geometry+.5)
      local progress=cooperative and (track.cooperativeSeconds or 0) or (track.localSeconds or 0)
      if progress>=times[2] and major<=10000 then result.quality=2 end
      if progress>=times[3] and major<=3000 and fit.looks>=3 then result.quality=3 end
      if progress>=times[4] and major<=500 and fit.geometry>=vrTracks.tuning.precisionGeometryDeg and fit.looks>=6 then result.quality=4 end
      if (cooperative and progress or track.localWallSeconds or progress)>=times[5] and major<100 and fit.looks>=12 and (cooperative or fit.geometry>=60) and age<=6 then result.quality=5 end
      if elapsed>60 then result.quality=math.min(result.quality,2) end
      if elapsed>180 then result.quality=1 end
    end
  end
  if age>15 then result.quality=math.min(result.quality,3) end
  if age>60 then result.quality=math.min(result.quality,2) end
  if age>180 then result.quality=math.min(result.quality,1) end
  if not track.positionReady then result.northM=nil; result.eastM=nil; result.ellipse=nil end
  return result
end
if vrJam then vrJam.trackSummary=vrTracks.summary end
if type(timer.scheduleFunction)=="function" then timer.scheduleFunction(vrTracks.service,nil,timer.getTime()+2) end

function vrEsm.text(value,limit)
  local text=tostring(value or ""):gsub("[%z\1-\31]","")
  local count=math.min(limit,#text)
  while count>0 and text:byte(count+1) and text:byte(count+1)>=128 and text:byte(count+1)<192 do count=count-1 end
  return text:sub(1,count)
end
function vrEsm.event(st,track,kind,now,summary,goal)
  local r=st.esm
  if kind=="FIX_READY" and track.lastFixEvent and track.lastFixEvent[2]==math.floor(now) and track.lastFixEvent[6]==goal then
    return track.lastFixEvent
  end
  r.eventSeq=r.eventSeq+1
  local ellipse=summary and summary.ellipse
  local event={r.eventSeq,math.floor(now),kind,track.id,vrEsm.text(track.displayName,24),goal or 0,
    ellipse and ellipse.majorM or 0,ellipse and ellipse.minorM or 0}
  table.insert(r.events,1,event)
  if #r.events>32 then table.remove(r.events) end
  if kind=="FIX_READY" then
    track.lastFixEvent=event
    local relevant=r.settings.focus==track.name
    for _,name in pairs(r.settings.focusSlots) do if r.tracks[name]==track then relevant=true end end
    for _,job in pairs(r.jobs) do if r.tracks[job.target]==track then relevant=true end end
    if r.settings.alerts=="ALL" or (r.settings.alerts=="FOCUSED" and relevant) then
      r.notification=event
      local unit=Unit.getByName(st.unitName)
      if safeExists(unit) and unit:getPlayerName() then
        msgToUnit(unit,string.format('[ESM] FIX READY - %s %s - Q%d\n95%% ellipse %.2f x %.2f km (full size)',
          track.id,event[5],goal or 0,event[7]*2/1000,event[8]*2/1000),6)
      end
    end
  end
  return event
end
function vrEsm.stable(object,summary,goal,now,epoch)
  if object.ready then return false end
  if summary.quality<goal or summary.age>6 or not summary.northM or not summary.ellipse then object.since=nil; object.last=nil; return false end
  if not object.last or now-object.last>3 or object.epoch~=epoch then object.since=now end
  object.last=now; object.epoch=epoch
  if now-(object.since or now)>=6 then object.ready=true; return true end
  return false
end
function vrEsm.release(st,slot,now)
  local job=st.esm.jobs[slot]
  if not job then return end
  if job.kind=="PARTNER" then st.esm.declined[job.id]=job.owner end
  st.esm.jobs[slot]=nil
  local function invalidate(receiver,target)
    local track=receiver.tracks[target]
    if track then track.differences={}; track.tdoaAt=nil; track.refitPreserveTime=track.fitTime; track.needsFit=true end
  end
  invalidate(st.esm,job.target)
  if job.kind=="OWN" then
    for _,peer in pairs(AEA.jammers) do
      for i,accepted in pairs(peer.esm and peer.esm.jobs or {}) do
        if accepted.kind=="PARTNER" and accepted.id==job.id and accepted.owner==st.unitName then
          peer.esm.jobs[i]=nil; invalidate(peer.esm,job.target)
        end
      end
    end
  end
end
function vrEsm.guidance(st,track,now)
  local a=track.localObservation
  if not a or now-a.time>6 then return {status="NO CURRENT OBSERVATION"} end
  local best,bestRank
  for name,peer in pairs(AEA.jammers) do
    if vrEsm.sameFlight(st,peer) and peer.esm.settings.sharing=="FLIGHT" and st.esm.settings.sharing=="FLIGHT" then
      local other=peer.esm.tracks[track.name]
      local b=other and other.localObservation
      local timing=vrEsm.timingPair(st,peer,track.name,now)
      local fresh=b and now-b.time<=6 and (other.effort or 0)>0
      local rank=(timing and 4 or 0)+(fresh and 2 or 0)
      if not best or rank>bestRank or (rank==bestRank and name<best.name) then
        best={name=name,observation=b,fresh=fresh}; bestRank=rank
      end
    end
  end
  if not best then return {status="LOCAL BASELINE"} end
  if not best.fresh then return {status="PARTNER NOT OBSERVING"} end
  if (track.effort or 0)<=0 then return {status="TRACK NOT BUILDING"} end
  local b=best.observation
  local separation=math.sqrt((a.n-b.n)^2+(a.e-b.e)^2)/1852
  local crossing=math.abs(math.deg(vrTracks.wrap(a.angle-b.angle)))
  local status=separation<15 and "INCREASE SEPARATION" or separation>60 and "REDUCE SEPARATION" or
    (crossing<30 or crossing>120) and "IMPROVE CROSSING ANGLE" or "GEOMETRY GOOD"
  local candidate={status=status,separationNm=math.floor(separation*10+.5)/10,crossingDeg=math.floor(crossing+.5),
    partnerNorthM=math.floor(b.n+.5),partnerEastM=math.floor(b.e+.5)}
  local memory=track.guideMemory or {}; track.guideMemory=memory
  if memory.pending~=status then memory.pending=status; memory.since=now end
  if not memory.status or now-memory.since>=4 then memory.status=status end
  candidate.status=memory.status
  local fit=track.estimate
  if fit and track.positionReady then
    local function score(n,e)
      local sep=math.sqrt((n-b.n)^2+(e-b.e)^2)/1852
      local angle=math.abs(math.deg(vrTracks.wrap(math.atan2(fit.e-e,fit.n-n)-math.atan2(fit.e-b.e,fit.n-b.n))))
      local penalty=math.max(0,15-sep)*8+math.max(0,sep-60)*8+
        math.max(0,30-angle)*2+math.max(0,angle-120)*2+math.abs(angle-70)*.04
      return penalty
    end
    local bearing=math.atan2(fit.e-a.e,fit.n-a.n)
    local preferred=memory.heading or st.esm.heading or math.deg(bearing)+90
    local heading,lowest
    -- Short, bounded projection; the partner is held at its measured position.
    for i=0,15 do
      local h=i*22.5
      local cost=score(a.n+2*1852*math.cos(math.rad(h)),a.e+2*1852*math.sin(math.rad(h)))+
        math.abs(math.deg(vrTracks.wrap(math.rad(h-preferred))))*.002
      if not lowest or cost<lowest then heading=h; lowest=cost end
    end
    if not memory.heading or now-(memory.headingAt or 0)>=6 then memory.heading=heading; memory.headingAt=now end
    candidate.headingDeg=memory.heading
  end
  return candidate
end
function vrEsm.update(st,now)
  local r=st.esm
  for name,track in pairs(r.tracks) do
    track.name=name
    local summary=vrTracks.summary(track,now)
    if not track.eventSeen then vrEsm.event(st,track,"NEW_EMITTER",now); track.eventSeen=true end
    if summary.age>15 and not track.signalLost then
      track.signalLost=true; vrEsm.event(st,track,"TRANSMISSION_LOST",now)
    elseif summary.age<=6 and track.signalLost then
      track.signalLost=false; vrEsm.event(st,track,"REACQUIRED",now)
    end
    if track.relocationAt and track.relocationAt~=(track.eventRelocationAt or -1) then
      track.eventRelocationAt=track.relocationAt
      vrEsm.event(st,track,"POSSIBLE_RELOCATION",now)
    end
    if summary.quality>=3 then track.qualifiedLocation=true end
    track.guidance=vrEsm.guidance(st,track,now)
    local job
    for _,entry in pairs(r.jobs) do if entry.kind=="OWN" and entry.target==name then job=entry end end
    local wanted=r.settings.alerts=="ALL" or r.settings.focus==name or job~=nil
    for _,focused in pairs(r.settings.focusSlots) do if focused==name then wanted=true end end
    local goal=job and job.goal or r.settings.goal
    local key=tostring(track.rebuildEpoch or 0).."/"..goal
    if not track.fixAttempt or track.fixAttempt.key~=key then track.fixAttempt={key=key} end
    local newlyReady=false
    if wanted then newlyReady=vrEsm.stable(track.fixAttempt,summary,goal,now,key) else track.fixAttempt.since=nil; track.fixAttempt.last=nil end
    if newlyReady then vrEsm.event(st,track,"FIX_READY",now,summary,goal) end
    if job and not job.completed and vrEsm.stable(job,summary,job.goal,now,track.rebuildEpoch or 0) then
      job.completed=math.floor(now)
      if not newlyReady then vrEsm.event(st,track,"FIX_READY",now,summary,job.goal) end
      local ellipse=summary.ellipse or {}
      local fix={id=track.id,label=vrEsm.text(track.displayName,24),at=job.completed,goal=job.goal,
        northM=summary.northM,eastM=summary.eastM,majorM=ellipse.majorM,minorM=ellipse.minorM,requestId=job.id}
      local ok,lat,lon=pcall(function() return coord.LOtoLL({x=summary.northM,y=0,z=summary.eastM}) end)
      if ok and type(lat)=="number" and type(lon)=="number" then
        fix.latitude=math.floor(lat*1e6+.5)/1e6; fix.longitude=math.floor(lon*1e6+.5)/1e6
      end
      table.insert(r.completed,1,fix); if #r.completed>4 then table.remove(r.completed) end
      for _,peer in pairs(AEA.jammers) do
        for _,accepted in pairs(peer.esm and peer.esm.jobs or {}) do
          if vrEsm.sameFlight(st,peer) and accepted.kind=="PARTNER" and accepted.id==job.id and accepted.owner==st.unitName then
            local other=peer.esm.tracks[name]
            if other then vrEsm.event(peer,other,"FIX_READY",now,summary,job.goal) end
          end
        end
      end
      if job.autoRelease then
        for slot,entry in pairs(r.jobs) do if entry==job then vrEsm.release(st,slot,now); break end end
      end
    end
  end
end
function vrEsm.list(receiver)
  local list={}
  for name,track in pairs(receiver.tracks) do list[#list+1]={name=name,track=track} end
  table.sort(list,function(a,b) return a.track.id<b.track.id end)
  return list
end
function vrEsm.trackId(receiver,id)
  for name,track in pairs(receiver.tracks) do if track.id==id then return name,track end end
end
function vrEsm.slot(unit,st,action,value,now)
  local receiver=vrEsm.ensure(unit,st,now)
  local cfg=receiver.settings
  local slot=tonumber(action:sub(-1))
  local isTiming=action:sub(1,8)=="esm_tdoa"
  local name,track
  if value=="CURRENT" then name=cfg.focus; track=name and receiver.tracks[name]
  elseif value~="NONE" then name,track=vrEsm.trackId(receiver,value) end
  if value~="NONE" and not track then return false,"ESM track changed; refresh selection" end
  if not isTiming then
    if name and cfg.focusSlots[3-slot]==name then return false,"Track already selected in other focus slot" end
    cfg.focusSlots[slot]=name
    if name then cfg.focus=name end
    return true,"Focus slot updated"
  end
  if name then
    if cfg.sharing~="FLIGHT" then return false,"Enable FLIGHT sharing first" end
    if now-track.lastObserved>15 then return false,"TDOA requires a fresh emitter observation" end
    local other=receiver.jobs[3-slot]
    if other and other.target==name then return false,"Emitter already occupies a TDOA slot" end
  end
  local old=receiver.jobs[slot]
  vrEsm.release(st,slot,now)
  if name then
    vrEsm.nextRequest=vrEsm.nextRequest+1
    receiver.jobs[slot]={kind="OWN",id="R"..vrEsm.nextRequest,identity=receiver.identity,
      target=name,trackId=track.id,unitId=track.unitId,object=track.object,at=now,
      goal=cfg.goal,autoRelease=cfg.autoRelease=="ON"}
  end
  local previous=old and receiver.tracks[old.target]
  if previous then previous.differences={}; previous.tdoaAt=nil; previous.refitPreserveTime=previous.fitTime; previous.needsFit=true end
  return true,"TDOA slot updated"
end
function vrEsm.apply(unit,st,action,value,now)
  local receiver=vrEsm.ensure(unit,st,now)
  local cfg=receiver.settings
  local selected=vrEsm.focus(receiver)
  local enums={esm_task={WIDE=true,BALANCED=true,FOCUS=true},
    esm_plan={ALL=true,EWR=true,SAM=true,SHORAD=true,SEA=true,OTHER=true,CUSTOM=true},esm_share={OFF=true,FLIGHT=true},
    esm_sector={ALL=true,FORWARD=true,SELECTED=true},esm_alerts={OFF=true,FOCUSED=true,ALL=true},
    esm_sound={OFF=true,ON=true},esm_auto_release={OFF=true,ON=true}}
  local fields={esm_task="task",esm_plan="plan",esm_share="sharing",esm_mode="fixMode",esm_assist="assist",esm_sector="sector",
    esm_alerts="alerts",esm_sound="sound",esm_auto_release="autoRelease"}
  if action=="esm_events" and value:match("^[0-8]$") then
    cfg.eventsPage=tonumber(value)
  elseif action=="esm_tdoa_finish" or action=="esm_tdoa_auto" then
    local id,choice=value:match("^(R%d+):([A-Z]+)$")
    local slot,job
    for i,entry in pairs(receiver.jobs) do if entry.kind=="OWN" and entry.id==id then slot=i; job=entry end end
    if not job or not vrEsm.validRequest(st,now,id) then return false,"TDOA request changed; refresh status" end
    if action=="esm_tdoa_auto" and (choice=="ON" or choice=="OFF") then
      job.autoRelease=choice=="ON"
      if job.autoRelease and job.completed then vrEsm.release(st,slot,now) end
    elseif action=="esm_tdoa_finish" and choice=="HOLD" and job.completed then job.autoRelease=false; job.holding=true
    elseif action=="esm_tdoa_finish" and choice=="RELEASE" then vrEsm.release(st,slot,now)
    else return false,"Unsupported TDOA completion action" end
  elseif action=="esm_page" and value:match("^[1-8]$") then
    cfg.choicesPage=tonumber(value)
  elseif action=="esm_focus1" or action=="esm_focus2" or action=="esm_tdoa1" or action=="esm_tdoa2" then
    return vrEsm.slot(unit,st,action,value,now)
  elseif action=="esm_focus" and value:match("^T%d+$") then
    local name=vrEsm.trackId(receiver,value)
    if not name then return false,"ESM track changed" end
    cfg.focus=name
  elseif action=="esm_watch_set" then
    local watch,count,ids={},0,{}
    for id in value:gmatch("[^,]+") do
      local name,track=vrEsm.trackId(receiver,id)
      if not track or watch[track.typeName] then return false,"Invalid watchlist selection" end
      watch[track.typeName]=true; count=count+1; ids[#ids+1]=id
    end
    if table.concat(ids,",")~=value or count>8 or #value>160 then return false,"Watchlist limit is eight types" end
    cfg.watch=watch; cfg.plan="CUSTOM"
  elseif enums[action] and enums[action][value] then
    cfg[fields[action]]=value
    if action=="esm_task" then receiver.activeCount=0; receiver.workload=0 end
    if action=="esm_share" and value=="OFF" then
      receiver.jobs={}; receiver.accepted=nil
      for _,track in pairs(receiver.tracks) do track.cooperativeAt=nil; track.cooperativeSeconds=0; track.tdoaAt=nil; track.differences={}; track.refitPreserveTime=track.fitTime; track.needsFit=true end
    elseif action=="esm_assist" then receiver.accepted=nil end
  elseif action=="esm_focus" and (value=="NEXT" or value=="PREVIOUS" or value=="CLEAR") then
    if value=="CLEAR" then cfg.focus=nil
    else
      local list=vrEsm.list(receiver)
      if #list==0 then return false,"No ESM tracks available" end
      local index=value=="NEXT" and 0 or 1
      for i,entry in ipairs(list) do if entry.name==cfg.focus then index=i; break end end
      index=(index+(value=="NEXT" and 1 or -1)-1)%#list+1
      cfg.focus=list[index].name
    end
  elseif action=="esm_goal" and (value=="Q3" or value=="Q4") then cfg.goal=value=="Q3" and 3 or 4
  elseif action=="esm_heading" and (value=="LEFT" or value=="RIGHT" or value=="TRACK") then
    if value=="TRACK" then
      if not selected or not selected.bearing then return false,"Select an observed ESM track first" end
      cfg.heading=math.floor(math.deg(selected.bearing.angle)+.5)%360
    else cfg.heading=(cfg.heading+(value=="LEFT" and -30 or 30))%360 end
  elseif action=="esm_watch" and (value=="ADD" or value=="REMOVE" or value=="CLEAR") then
    if value=="CLEAR" then cfg.watch={}
    else
      if not selected or not selected.typeName then return false,"Select an observed ESM track first" end
      local count=0; for _ in pairs(cfg.watch) do count=count+1 end
      if value=="ADD" then
        if not cfg.watch[selected.typeName] and count>=8 then return false,"Custom watchlist is full (8 types)" end
        cfg.watch[selected.typeName]=true
      else cfg.watch[selected.typeName]=nil end
    end
  elseif action=="esm_memory" and (value=="AUTO" or value=="HOLD" or value=="DROP") then
    if not selected then return false,"Select an ESM track first" end
    if value=="DROP" then
      receiver.tracks[cfg.focus]=nil; cfg.focus=nil
      if receiver.request and receiver.request.trackId==selected.id then receiver.request=nil end
    else selected.held=value=="HOLD" end
  elseif action=="esm_fix" and (value=="REQUEST" or value=="CANCEL") then
    if value=="CANCEL" then
      for slot in pairs(receiver.jobs) do vrEsm.slot(unit,st,"esm_tdoa"..slot,"NONE",now) end
    else
      local slot=not receiver.jobs[1] and 1 or not receiver.jobs[2] and 2
      if not slot then return false,"Both TDOA slots are occupied" end
      return vrEsm.slot(unit,st,"esm_tdoa"..slot,"CURRENT",now)
    end
  elseif (action=="esm_accept" or action=="esm_decline") and value:match("^R%d+$") and #value<=12 then
    local found
    for _,entry in ipairs(vrEsm.incoming(st,now)) do if entry.request.id==value then found=entry end end
    if not found then return false,"Request expired or unavailable" end
    if action=="esm_decline" then
      receiver.declined[value]=found.owner.unitName
      for slot,job in pairs(receiver.jobs) do if job.id==value then receiver.jobs[slot]=nil end end
    else
      vrEsm.assist(st,now)
      local joined=false
      for _,job in pairs(receiver.jobs) do if job.id==value then joined=true end end
      if not joined then return false,"Both TDOA slots are occupied" end
    end
  elseif action=="esm_reset" and value=="" then
    receiver.settings=vrEsm.defaults(); receiver.jobs={}; receiver.accepted=nil; receiver.declined={}
  else return false,"Unsupported ESM action or value" end
  return true,"ESM setting applied"
end
function vrEsm.sharedBy(st,job,now)
  if job.kind~="PARTNER" then return nil end
  local owner=AEA.jammers[job.owner]
  if not owner or not vrEsm.sameFlight(st,owner) or not vrEsm.validRequest(owner,now,job.id) then return nil end
  local unit=Unit.getByName(owner.unitName)
  local ok,name=pcall(function() return unit:getCallsign() end)
  if ok and type(name)=="number" then name=tostring(name) end
  if not ok or (type(name)~="string" and type(name)~="number") or tostring(name)=="" then
    ok,name=pcall(function() return unit:getPlayerName() end)
  end
  if not ok or type(name)~="string" or name=="" then
    name=vrEsm.testReceiver(unit) and "Springfield14 (SIM)" or owner.unitName
  end
  return vrEsm.text(name,24)
end
function vrEsm.report(unit,st,now)
  local receiver=vrEsm.ensure(unit,st,now)
  local cfg=receiver.settings
  local result={task=cfg.task,plan=cfg.plan,goal="Q"..cfg.goal,sharing=cfg.sharing,fixMode=cfg.fixMode,
    assist=cfg.assist,sector=cfg.sector,heading=cfg.heading,watch={},trackCount=0,
    workload=receiver.workload or 0,available=0,revisit=2,alerts=cfg.alerts,sound=cfg.sound,autoRelease=cfg.autoRelease,
    eventEpoch=receiver.eventEpoch,eventLast=receiver.eventSeq,eventPage=cfg.eventsPage,eventTotal=#receiver.events,
    notification=receiver.notification,missionTime=math.floor(now),completedFix=receiver.completed[1]}
  local test=GROWLER_ESM_TEST
  if type(test)=="table" and test.version==1 and test.ownerName==st.unitName then
    local peer=AEA.jammers[test.unitName]
    local used,busy=0,0
    for _,job in pairs(peer and peer.esm and peer.esm.jobs or {}) do
      used=used+1; if job.kind=="BUSY" then busy=busy+1 end
    end
    local live=peer and vrEsm.live(peer)==true or false
    local applied=test.enabled==true and live and (test.busy==true and busy==2 or test.busy~=true and busy==0) or
      test.enabled~=true and not (peer and peer.esm)
    result.testReceiver={enabled=test.enabled==true,busy=test.busy==true,live=live,used=used,pending=not applied,
      lastAction=vrEsm.text(test.lastAction or "Helper ready",48),lastResult=test.lastRequestResult and vrEsm.text(test.lastRequestResult,72)}
  end
  if cfg.eventsPage>0 then
    result.events={}
    for i=(cfg.eventsPage-1)*4+1,math.min(cfg.eventsPage*4,#receiver.events) do result.events[#result.events+1]=receiver.events[i] end
  end
  for family in pairs(cfg.watch) do
    result.watch[#result.watch+1]=tostring(vrHarmDesignations[vrHarmIds[family]] or family):sub(1,32)
  end
  table.sort(result.watch)
  for _ in pairs(receiver.tracks) do result.trackCount=result.trackCount+1 end
  for _,peer in pairs(AEA.jammers) do
    if vrEsm.sameFlight(st,peer) and peer.esm.settings.sharing=="FLIGHT" then result.available=result.available+1 end
  end
  local selected=vrEsm.focus(receiver)
  if selected then
    local summary=vrTracks.summary(selected,now)
    result.focus={id=selected.id,label=tostring(selected.displayName):sub(1,40),quality=summary.quality,
      age=summary.age,held=selected.held==true,watched=cfg.watch[selected.typeName]==true,
      contributors=summary.contributors,source=summary.source,tdoa=summary.tdoa,geometry=summary.geometry or 0,
      objectiveMet=summary.quality>=cfg.goal,guidance=selected.guidance}
    result.revisit=selected.revisit or 2
    if summary.ellipse then
      result.focus.majorM=summary.ellipse.majorM; result.focus.minorM=summary.ellipse.minorM; result.focus.headingDeg=summary.ellipse.headingDeg
      if summary.northM and summary.eastM then
        local ok,lat,lon=pcall(function() return coord.LOtoLL({x=summary.northM,y=0,z=summary.eastM}) end)
        if ok and type(lat)=="number" and type(lon)=="number" then result.focus.latitude=lat; result.focus.longitude=lon end
      end
    end
    local reason="COLLECTING"
    if summary.age>15 then reason="EMITTER SILENT"
    elseif summary.quality>=cfg.goal then reason="MAINTAINING TRACK"
    elseif not selected.estimate or (summary.geometry or 0)<vrTracks.tuning.precisionGeometryDeg then reason="POOR CROSSING ANGLE"
    elseif summary.quality>=3 and (summary.ellipse.majorM or 0)>500 then reason="LOCATION UNCERTAINTY" end
    result.focus.limiting=reason
  end
  result.options={}; result.watchIds={}; result.focusSlots={}; result.tdoaSlots={}; result.tdoaUsed=0
  result.activeCount=receiver.activeCount or 0; result.capacity=cfg.task=="WIDE" and 10 or cfg.task=="FOCUS" and 2 or 5
  result.rate=cfg.task=="WIDE" and .75 or cfg.task=="FOCUS" and 2 or 1
  local choices=vrEsm.list(receiver)
  local families={}
  for _,entry in ipairs(choices) do
    local kind=entry.track.typeName
    if not families[kind] then
      families[kind]=entry.track.id
      if cfg.watch[kind] then result.watchIds[#result.watchIds+1]=entry.track.id end
    end
  end
  cfg.choicesPage=math.max(1,math.min(cfg.choicesPage,math.max(1,math.ceil(#choices/4))))
  result.choicesPage=cfg.choicesPage; result.choicesTotal=#choices
  for index,entry in ipairs(choices) do
    if cfg.eventsPage==0 and index>(cfg.choicesPage-1)*4 and index<=cfg.choicesPage*4 then
    result.options[#result.options+1]={id=entry.track.id,label=tostring(entry.track.displayName):sub(1,32),
      quality=vrTracks.summary(entry.track,now).quality,family=families[entry.track.typeName],typeName=tostring(entry.track.typeName):sub(1,64),
      watched=cfg.watch[entry.track.typeName]==true}
    end
  end
  for slot=1,2 do
    local t=cfg.focusSlots[slot] and receiver.tracks[cfg.focusSlots[slot]]
    result.focusSlots[slot]=t and t.id or "NONE"
    result["focusLabel"..slot]=t and (t.id.." | "..tostring(t.displayName):sub(1,32)) or "Select emitter"
    local job=receiver.jobs[slot]
    if job then
      result.tdoaUsed=result.tdoaUsed+1
      local track=receiver.tracks[job.target]
      local item={id=track and track.id or "NONE",label=job.kind=="BUSY" and "TEST SLOT OCCUPIED" or track and tostring(track.displayName):sub(1,32) or "Awaiting observation",
        kind=job.kind,requestId=job.id,status="WAITING FOR PARTNER"}
      if track then item.liveQuality=vrTracks.summary(track,now).quality end
      local owner=job.kind=="PARTNER" and AEA.jammers[job.owner] or st
      local request=vrEsm.validRequest(owner,now,job.id)
      if request then
        item.goal=request.goal; item.completed=request.completed; item.autoRelease=request.autoRelease==true; item.holding=request.holding
        item.expiresIn=math.max(0,math.floor(300-(now-request.at)))
      end
      item.sharedBy=vrEsm.sharedBy(st,job,now)
      if job.kind=="PARTNER" then item.status="SHARED BY "..(item.sharedBy or "UNAVAILABLE") end
      for _,peer in pairs(AEA.jammers) do
        if vrEsm.sameFlight(st,peer) and vrEsm.timingPair(st,peer,job.target,now) then
          item.status="PARTNER NOT OBSERVING"
          local other=peer.esm.tracks[job.target]
          if track and other and now-track.lastObserved<=2 and now-other.lastObserved<=2 then
            item.status=track.cooperativeAt and now-track.cooperativeAt<=2 and "FIX IN PROGRESS" or "POOR CROSSING ANGLE"
          end
        end
      end
      if item.completed then item.status=item.holding and "HOLDING TDOA - OBJECTIVE MET" or "OBJECTIVE MET - HOLD / RELEASE" end
      result.tdoaSlots[slot]=item
    else result.tdoaSlots[slot]={id="NONE",label="Empty",kind="EMPTY",status="AVAILABLE"} end
  end
  return result
end

local function vrCommand(playerName,action,value,slotUnit)
  local unit,st=vrFindPlayer(playerName,slotUnit)
  if not unit then return vrResult(false,"No active Growler slot for this pilot") end
  action=tostring(action or "")
  value=tostring(value or "")
  local now=timer.getTime()

  if action:sub(1,4)=="esm_" then
    local ok,message=vrEsm.apply(unit,st,action,value,now)
    return vrResult(ok,message)
  elseif action=="waypoint" then
    -- Read-only snapshot, reusing all existing emitter eligibility checks.
    local gm=vrUiTargets(unit,st)[value]
    if not gm then return vrResult(false,"Emitter is no longer eligible") end
    local receiver=vrEsm.ensure(unit,st,now)
    local track=receiver.tracks[value]
    if not track or track.object~=gm.bestUnit or track.unitId~=tostring(gm.bestUnit:getID()) then
      return vrResult(false,"No correlated ESM track; collect a location first")
    end
    local estimate=vrTracks.summary(track,now)
    if not estimate.northM or not estimate.ellipse or estimate.age>15 or estimate.quality<2 then
      return vrResult(false,"ESM location unresolved or stale; refresh the track before transfer")
    end
    local point={x=estimate.northM,z=estimate.eastM}
    local terrain,height=pcall(function() return land.getHeight({x=point.x,y=point.z}) end)
    if not terrain or not vrTracks.finite(height) then return vrResult(false,"Estimated-location terrain elevation unavailable") end
    point.y=math.max(0,height)
    local own=unit:getPoint()
    local estimatedRange=math.sqrt((own.x-point.x)^2+(own.z-point.z)^2)/1852
    if estimatedRange>100 then return vrResult(false,"Estimated location exceeds the 100 NM transfer limit") end
    local converted,lat,lon=pcall(function() return coord.LOtoLL(point) end)
    local idOk,unitId=pcall(function() return unit:getID() end)
    -- DCS can return Unit.getID() as a numeric string. Keep the identity check,
    -- but normalize it before JSON serialization instead of rejecting the pilot.
    unitId=idOk and tonumber(unitId) or nil
    if not unitId or unitId~=unitId or unitId<1 or unitId>1e12 or unitId%1~=0 then
      return vrResult(false,"Aircraft ID unavailable in mission adapter v"..VR_MISSION_VERSION)
    end
    if not converted or type(lat)~="number" or type(lon)~="number" or type(point.y)~="number" then
      return vrResult(false,"Waypoint coordinate conversion unavailable")
    end
    return vrJson({ok=true,name=value,displayName=gm.uiDisplayName,latitude=lat,longitude=lon,
      elevationFt=math.floor(point.y/0.3048+0.5),unit=st.unitName,unitId=unitId,rangeNm=estimatedRange,
      coordinateSource="ESM_ESTIMATE",trackId=estimate.id,trackQuality=estimate.quality,observationAge=estimate.age,
      missionVersion=VR_MISSION_VERSION})
  elseif action:match("^pod_") then
    if action=="pod_target" then
      local ok,message=vrJam.select(unit,st,value,now)
      return vrResult(ok,message)
    end
    local ok,message=vrJam.command(st,action,value,now)
    return vrResult(ok,message)
  elseif action=="xmit" and value=="ON" then
    if st.lockoutUntil and now<st.lockoutUntil then return vrResult(false,"Jammer cooling down") end
    st.xmit=true
  elseif action=="xmit" and value=="OFF" then
    st.xmit=false
    st.jammedSams={}
    releaseOwnedExcept(st.unitName,nil,now)
    st.assigned={}
  elseif action=="targeting" and (value=="AUTO" or value=="MANUAL") then
    st.targetingMode=value
    st.nextManualMenuRefresh=0
  elseif action=="preset" and (value=="OFFENSIVE" or value=="BALANCED" or value=="DEFENSIVE") then
    st.jamPreset=value
    st.nextManualMenuRefresh=0
  elseif action=="f10_markers" and (value=="ON" or value=="OFF") then
    st.rwr=false; st.rwrMode="NORMAL"; st.rwrLastMsg=""
    st.vrF10Enabled=(value=="ON"); st.vrF10Owner=playerName
    vrRefreshF10(unit,st)
    return vrResult(true,st.vrF10Enabled and "F10 markers shown" or "F10 markers hidden")
  elseif action=="rwr" and (value=="ON" or value=="OFF") then
    st.rwr=(value=="ON")
    if not st.rwr then for key,_ in pairs(AEA.rwrMarkers) do clearRwrMarker(key) end end
  elseif action=="rwr_mode" and (value=="NORMAL" or value=="STICKY") then
    st.rwrMode=value
  elseif action=="clear_markers" and value=="" then
    for key,_ in pairs(AEA.rwrMarkers) do clearRwrMarker(key) end
  elseif action=="display" and (value=="COMPACT" or value=="FULL") then
    st.displayMode=value
  elseif action=="loadout" and LOADOUTS[value]~=nil then
    if st.loadoutAuto then return vrResult(false,"Loadout is detected from installed CJS pods") end
    st.loadout=value
    st.nextManualMenuRefresh=0
  elseif action=="power" and (value=="LOW" or value=="NORM" or value=="HIGH") then
    return vrResult(false,"Use per-pod barrage power controls")
  elseif action=="band" and (value=="BOTH" or value=="S-BAND" or value=="X-BAND") then
    return vrResult(false,"Use a supported per-pod band")
  elseif action=="offensive_bias" and (value=="AUTO" or value=="FORWARD" or value=="LEFT" or value=="RIGHT" or value=="AFT") then
    st.dir=value
  elseif action=="defensive_sector" and (value=="ANY" or value=="FORWARD" or value=="LEFT" or value=="RIGHT" or value=="AFT") then
    if value=="ANY" then st.defDir=nil else st.defDir=value end
  elseif action=="messages" and (value=="LOW" or value=="NORM" or value=="DEBUG") then
    st.messages=value
  elseif action=="clear_targets" and value=="" then
    manualClearTargets(st)
    st.nextManualMenuRefresh=0
  elseif action=="target" and value~="" then
    if st.targetingMode~="MANUAL" then return vrResult(false,"Set targeting mode to MANUAL first") end
    if not st.manualTargets[value] then
      local targetMap=vrUiTargets(unit,st)
      if not targetMap[value] then return vrResult(false,"Emitter is no longer available") end
    end
    manualToggleTarget(unit,st,value)
  elseif action=="reset_defaults" and value=="" then
    st.power=DEFAULTS.power
    st.band=DEFAULTS.band
    st.maxTargets=DEFAULTS.maxTargets
    st.dir=DEFAULTS.dir
    st.targetingMode=DEFAULTS.targetingMode
    if not st.loadoutAuto then st.loadout=DEFAULTS.loadout end
    st.jamPreset=DEFAULTS.jamPreset
    st._appliedPreset=nil
    for _,pod in ipairs(st.jammingPods or {}) do pod.mode="BARRAGE"; pod.power="NORM"; pod.analysisTracks={} end
    st.defDir=DEFAULTS.defDir
    st.displayMode=DEFAULTS.displayMode
    st.rwrMode=DEFAULTS.rwrMode
    st.nextDefKill=0
    manualClearTargets(st)
    for key,_ in pairs(AEA.rwrMarkers) do clearRwrMarker(key) end
    st.nextManualMenuRefresh=0
  else
    return vrResult(false,"Unsupported action or value")
  end

  computeAllocation(st)
  pushStatus(st,unit,true)
  return vrResult(true,"Applied")
end

vrEsmMenu=function(unit,st,root)
  local gid=unit:getGroup():getID()
  local function sub(label,parent) return missionCommands.addSubMenuForGroup(gid,label,parent) end
  local menu=sub("ESM SETUP",root)
  local function add(label,parent,action,value)
    missionCommands.addCommandForGroup(gid,label,parent,function()
      local player=unit:getPlayerName()
      local current,settings=vrFindPlayer(player,st.unitName)
      if not current then return end
      local applied,message=vrEsm.apply(current,settings,action,value,timer.getTime())
      msgToUnit(current,"[ESM] "..message,5)
    end)
  end
  local function options(label,action,values)
    local parent=sub(label,menu)
    for _,value in ipairs(values) do add(value,parent,action,value) end
  end
  options("COLLECTION TASK","esm_task",{"WIDE","BALANCED","FOCUS"})
  options("THREAT PLAN","esm_plan",{"ALL","EWR","SAM","SHORAD","SEA","OTHER","CUSTOM"})
  local alerts=sub("ALERTS / COMPLETION",menu)
  for _,value in ipairs({"OFF","FOCUSED","ALL"}) do add("ALERTS "..value,alerts,"esm_alerts",value) end
  for _,value in ipairs({"OFF","ON"}) do
    add("CHIME "..value,alerts,"esm_sound",value)
    add("NEW REQUEST AUTO RELEASE "..value,alerts,"esm_auto_release",value)
  end
  local slots=sub("FOCUS / TDOA SLOTS",menu)
  for _,action in ipairs({"esm_focus1","esm_focus2","esm_tdoa1","esm_tdoa2"}) do
    add(action.." SELECT",slots,action,"CURRENT")
    add(action.." CLEAR",slots,action,"NONE")
  end
  for slot=1,2 do
    local index=slot
    local completion=sub("TDOA "..slot.." COMPLETION",slots)
    for _,value in ipairs({"HOLD","RELEASE","AUTO ON","AUTO OFF"}) do
      local choice=value
      missionCommands.addCommandForGroup(gid,value,completion,function()
        local current,settings=vrFindPlayer(unit:getPlayerName(),st.unitName)
        if not current then return end
        local receiver=vrEsm.ensure(current,settings,timer.getTime())
        local job=receiver.jobs[index]
        if not job then msgToUnit(current,"[ESM] Slot is empty",5); return end
        local action=choice:sub(1,4)=="AUTO" and "esm_tdoa_auto" or "esm_tdoa_finish"
        local argument=job.id..":"..(choice:sub(1,4)=="AUTO" and choice:sub(6) or choice)
        if choice=="RELEASE" and job.kind=="PARTNER" then action="esm_tdoa"..index; argument="NONE" end
        local _,message=vrEsm.apply(current,settings,action,argument,timer.getTime())
        msgToUnit(current,"[ESM] "..message,5)
      end)
    end
  end
  local history=sub("ACTIVITY HISTORY",menu)
  for page=1,8 do
    local index=page
    missionCommands.addCommandForGroup(gid,"EVENT PAGE "..page,history,function()
      local current,settings=vrFindPlayer(unit:getPlayerName(),st.unitName)
      if not current then return end
      local receiver=vrEsm.ensure(current,settings,timer.getTime())
      local lines={"[ESM] Activity history - page "..index}
      for i=(index-1)*4+1,math.min(index*4,#receiver.events) do
        local e=receiver.events[i]
        lines[#lines+1]=e[2].."s / "..e[4].." "..e[5].." / "..e[3]:gsub("_"," ")
      end
      msgToUnit(current,table.concat(lines,"\n"),12)
    end)
  end
  local focus=sub("FOCUS / WATCHLIST",menu)
  for _,value in ipairs({"NEXT","PREVIOUS","CLEAR"}) do add(value.." TRACK",focus,"esm_focus",value) end
  for _,value in ipairs({"Q3","Q4"}) do add(value.." OBJECTIVE",focus,"esm_goal",value) end
  for _,value in ipairs({"ADD","REMOVE","CLEAR"}) do add(value.." WATCH TYPE",focus,"esm_watch",value) end
  local coop=sub("COOPERATION",menu)
  for _,value in ipairs({"OFF","FLIGHT"}) do add("SHARING "..value,coop,"esm_share",value) end
  for _,value in ipairs({"REQUEST","CANCEL"}) do add(value.." FIX",coop,"esm_fix",value) end
  for _,action in ipairs({"esm_accept","esm_decline"}) do
    local replyAction=action
    missionCommands.addCommandForGroup(gid,action=="esm_accept" and "ACCEPT REQUEST" or "DECLINE REQUEST",coop,function()
      local current,settings=vrFindPlayer(unit:getPlayerName(),st.unitName)
      if not current then return end
      local incoming=vrEsm.incoming(settings,timer.getTime())[1]
      if not incoming then msgToUnit(current,"[ESM] No pending request",5); return end
      local ok,message=vrEsm.apply(current,settings,replyAction,incoming.request.id,timer.getTime())
      msgToUnit(current,"[ESM] "..message,5)
    end)
  end
  local sector=sub("SECTOR PRIORITY",menu)
  for _,value in ipairs({"ALL","FORWARD","SELECTED"}) do add(value,sector,"esm_sector",value) end
  for _,value in ipairs({"LEFT","RIGHT","TRACK"}) do add("HEADING "..value,sector,"esm_heading",value) end
  local memory=sub("TRACK MEMORY",focus)
  for _,value in ipairs({"AUTO","HOLD","DROP"}) do add(value,memory,"esm_memory",value) end
  add("RESTORE ESM DEFAULTS",menu,"esm_reset","")
  missionCommands.addCommandForGroup(gid,"ESM STATUS",menu,function()
    local current,settings=vrFindPlayer(unit:getPlayerName(),st.unitName)
    if not current then return end
    local report=vrEsm.report(current,settings,timer.getTime())
    local focus=report.focus
    msgToUnit(current,"[ESM] "..report.task.." / "..report.plan.." / "..report.sharing.."\n"..
      (focus and focus.id.." "..focus.label.." Q"..focus.quality.." / "..focus.limiting or "No focus track")..
      "\n"..report.available.." available partners | "..report.workload.."% workload | "..report.revisit.."s revisit",10)
  end)
end

local function vrTargetRecord(target,targetMap,st,unit)
  local entry=targetMap[target.targetName]
  local record={name=target.targetName,rangeNm=target.rangeNm,selected=target.selected,
    category=entry.uiCategory,harmCodes=entry.uiHarmCodes,displayName=entry.uiDisplayName,parentGroup=entry.parentGroup}
  if vrJam and vrJam.profile then
    local profile=vrJam.profile(entry.bestUnit)
    record.band=profile.band; record.jamSupported=profile.effects==true
  end
  local track=st.esm and st.esm.tracks[target.targetName]
  if track and track.object==entry.bestUnit and track.unitId==tostring(entry.bestUnit:getID()) then
    record.track=vrTracks.summary(track,timer.getTime())
    local t=record.track
    if t.northM then
      local ok,lat,lon=pcall(function() return coord.LOtoLL({x=t.northM,y=0,z=t.eastM}) end)
      if ok then t.latitude=lat; t.longitude=lon end
      local own=unit:getPoint()
      t.rangeNm=math.sqrt((own.x-t.northM)^2+(own.z-t.eastM)^2)/1852
    end
  end
  return record
end

local function vrStatus(playerName,slotUnit)
  local unit,st,reason=vrFindPlayer(playerName,slotUnit)
  if not unit then return vrJson({ready=false,message=reason or "No active Growler slot",missionVersion=VR_MISSION_VERSION}) end
  computeAllocation(st)
  local status={
    esmTrackVersion=1,esmSettingsVersion=4,esm=vrEsm.report(unit,st,timer.getTime()),
    targetScope="RADAR",targetPagingVersion=1,selectedTargets={},ready=true,player=playerName,unit=st.unitName,xmit=st.xmit==true,rwr=st.rwr==true,
    missionVersion=VR_MISSION_VERSION,
    jammingModel="TRACK_POD",jammingModelVersion=2,
    jammingVersion=1,podAssignmentVersion=1,jammingPods=vrJam.report(st),barrageMinQuality=vrJam.barrageMinQuality,
    ewDatalink=true,ewDatalinkVersion=1,missionGeneration=VR_MISSION_GENERATION,
    coalition=unit:getCoalition(),slotId=tostring(unit:getID()),
    f10Markers=st.vrF10Enabled==true,f10Available=true,transmitterLocations=true,transmitterFilters=true,
    transmitterRange=true,waypointExport=true,waypointEstimateVersion=1,emitterMaxRangeNm=100,
    power=st.power,band=st.band,offensiveBias=st.dir,defensiveSector=st.defDir or "ANY",
    targetingMode=st.targetingMode,preset=st.jamPreset,loadout=st.loadout,
    loadoutAuto=st.loadoutAuto==true,loadoutMessage=st.loadoutMessage,loadoutSource=st.loadoutSource,
    messages=st.messages,displayMode=st.displayMode,rwrMode=st.rwrMode,
    heat=st.heat or 0,lockoutSeconds=math.max(0,(st.lockoutUntil or 0)-timer.getTime()),
    offPods=st._offPods or 0,defPods=st._defPods or 0,pods=st._pods or 0,
    jammedSams={},targets={},
  }
  for _,report in ipairs(st.jammedSams or {}) do status.jammedSams[#status.jammedSams+1]=report end
  local targetMap=vrUiTargets(unit,st)
  status.targetLabels={}
  for _,name in ipairs(st.manualOrder or {}) do
    if st.manualTargets[name] then status.selectedTargets[#status.selectedTargets+1]=name end
  end
  for name,gm in pairs(targetMap) do
    if (st.manualTargets or {})[name] then status.targetLabels[name]=gm.uiDisplayName end
  end
  -- Active reports can remain beyond the UI export's 100 NM view limit.
  if next(st.assigned or {}) then
    for name,gm in pairs(emitterTargetMapForJammer(unit,st)) do
      if st.assigned[name] then status.targetLabels[name]=vrRadarLabel(gm.bestUnit) end
    end
  end
  if st.targetingMode=="MANUAL" then
    local targetList=sortedTargetsForMenu(targetMap,st)
    status.targetTotal=#targetList
    status.omittedTargets=#targetList
    for _,target in ipairs(targetList) do
      status.targets[#status.targets+1]=vrTargetRecord(target,targetMap,st,unit)
      status.omittedTargets=#targetList-#status.targets
      if #vrJson(status)>3800 then
        status.targets[#status.targets]=nil
        status.omittedTargets=#targetList-#status.targets
        break
      end
    end
  end
  -- Very long names still must not prevent authoritative controls from refreshing.
  if #vrJson(status)>3800 then
    status.targets={}; status.targetLabels={}; status.omittedTargets=status.targetTotal
  end
  -- Keep authoritative selections and pod controls even with 256-byte editor
  -- names. Jam text is optional presentation; never let it break STATUS.
  while #vrJson(status)>3800 and #status.jammedSams>0 do
    table.remove(status.jammedSams)
    status.jamReportsOmitted=(status.jamReportsOmitted or 0)+1
  end
  -- Raw type names duplicate the bounded option labels/family IDs and are
  -- unused by current controls. Preserve every paged choice before trimming.
  if #vrJson(status)>3800 then
    for _,option in ipairs(status.esm.options) do option.typeName=nil end
  end
  if #vrJson(status)>3800 then
    for i,label in ipairs(status.esm.watch or {}) do status.esm.watch[i]=vrEsm.text(label,16) end
    for i=1,2 do
      if status.esm['focusLabel'..i]=='Select emitter' then status.esm['focusLabel'..i]=nil end
    end
    status.esm.fixMode=nil; status.esm.assist=nil
    local focus=status.esm.focus
    if focus then
      for _,key in ipairs({'latitude','longitude','headingDeg'}) do
        if type(focus[key])=='number' then focus[key]=math.floor(focus[key]*1e6+.5)/1e6 end
      end
    end
  end
  while #vrJson(status)>3800 and #(status.esm.events or {})>0 do
    table.remove(status.esm.events); status.esm.eventsOmitted=(status.esm.eventsOmitted or 0)+1
  end
  if #vrJson(status)>3800 then
    for _,option in ipairs(status.esm.options) do option.label=vrEsm.text(option.label,16) end
  end
  while #vrJson(status)>3800 and #status.esm.options>0 do
    table.remove(status.esm.options); status.esm.optionsOmitted=(status.esm.optionsOmitted or 0)+1
  end
  -- Extreme legal mission names can fill most of the reply with selections.
  -- Keep active jobs/settings, but disclose omitted advisory detail explicitly.
  if #vrJson(status)>3800 then
    status.esm.focus=nil; status.esm.completedFix=nil; status.esm.watch={}
    status.esm.detailOmitted=true
  end
  if #vrJson(status)>3800 then
    status.loadoutMessage=nil; status.esm.testReceiver=nil
    for _,job in ipairs(status.esm.tdoaSlots or {}) do job.label=vrEsm.text(job.label,16); job.sharedBy=nil end
  end
  if #vrJson(status)>3800 then
    -- Legacy global presentation fields duplicate the per-pod model.
    status.power=nil; status.band=nil; status.messages=nil; status.displayMode=nil; status.rwrMode=nil
    status.esm.available=nil; status.esm.revisit=nil; status.esm.workload=nil; status.esm.eventEpoch=nil
    status.esm.eventLast=nil; status.esm.eventTotal=nil; status.esm.missionTime=nil
    status.esm.notification=nil; status.esm.detailOmitted=true
  end
  if #vrJson(status)>3800 then
    -- Pathological but legal editor/pilot names must still yield a bounded,
    -- explicit failure rather than a transport timeout. F10 remains available.
    return vrJson({ready=false,xmit=st.xmit==true,missionVersion=VR_MISSION_VERSION,
      message="EW status exceeds capacity; use F10 to clear selections or shorten mission names"})
  end
  return vrJson(status)
end

local function vrTargets(playerName,slotUnit,offset)
  local unit,st=vrFindPlayer(playerName,slotUnit)
  if not unit then return vrJson({}) end
  vrEsm.ensure(unit,st,timer.getTime())
  local targetMap=vrUiTargets(unit,st)
  local targetList=sortedTargetsForMenu(targetMap,st)
  local page={version=1,offset=offset or 1,nextOffset=0,total=#targetList,omitted=0,items={}}
  if offset and (type(offset)~="number" or offset%1~=0 or offset<1 or offset>MAX_EMITTERS_CONSIDERED) then
    return vrJson({unsupported=true})
  end
  for index=offset or 1,#targetList do
    local record=vrTargetRecord(targetList[index],targetMap,st,unit)
    page.items[#page.items+1]=record
    if #vrJson(page)>3770 then
      page.items[#page.items]=nil
      local kept=page.items
      page.items={record}
      local oversized=#vrJson(page)>3770
      page.items=kept
      if oversized then
        page.omitted=page.omitted+1
      else
        page.nextOffset=index
        break
      end
    end
  end
  -- Legacy clients get a bounded first page. Updated clients request every page.
  return vrJson(offset and page or page.items)
end

local function vrMapPoint(object)
  if not object then return nil end
  local ok,point=pcall(function() return object:getPoint() end)
  if not ok or type(point)~="table" then return nil end
  local x,z=point.x,point.z
  if type(x)~="number" or type(z)~="number" or x~=x or z~=z or math.abs(x)>1e9 or math.abs(z)>1e9 then return nil end
  local result={northM=math.floor(x+0.5),eastM=math.floor(z+0.5)}
  if type(point.y)=="number" and point.y==point.y and math.abs(point.y)<1e7 then result.heightFt=math.floor(point.y/0.3048+0.5) end
  return result
end

local function vrAircraftPoint(unit)
  local own=vrMapPoint(unit)
  if not own then return nil end
  local ok,pose=pcall(function() return unit:getPosition() end)
  if ok and type(pose)=="table" and type(pose.x)=="table" then
    local x,z=pose.x.x,pose.x.z
    if type(x)=="number" and type(z)=="number" and x==x and z==z and math.abs(x)<2 and math.abs(z)<2 and math.abs(x)+math.abs(z)>1e-9 then
      own.headingDeg=(math.deg(math.atan2(z,x))+360)%360
    end
  end
  return own
end

local function vrMap(playerName,page,filter,rangeNm,slotUnit)
  local unit,st=vrFindPlayer(playerName,slotUnit)
  if not unit then return vrJson({available=false,message="No active Growler slot"}) end
  local own=vrAircraftPoint(unit)
  if not own then return vrJson({available=false,message="Aircraft position unavailable"}) end
  if not page or page==0 then
    local result={version=2,trackVersion=1,available=true,unit=st.unitName,time=timer.getTime(),
      slotId=tostring(unit:getID()),coalition=unit:getCoalition(),missionGeneration=VR_MISSION_GENERATION,
      ownship=own,contacts={},total=0,omitted=0,page=0}
    local receiver=st.esm
    local identity=tostring(unit:getID()).."/"..tostring(unit:getPlayerName()).."/"..tostring(unit:getCoalition())
    local ordered={}
    if receiver and receiver.identity==identity then
      for name,track in pairs(receiver.tracks) do
        if result.time-track.lastObserved<=600 or track.held then
          ordered[#ordered+1]={name=name,track=track,selected=(st.manualTargets or {})[name]==true}
        end
      end
    end
    table.sort(ordered,function(a,b)
      if a.selected~=b.selected then return a.selected end
      if a.track.lastObserved~=b.track.lastObserved then return a.track.lastObserved>b.track.lastObserved end
      return a.name<b.name
    end)
    result.total=#ordered
    for _,entry in ipairs(ordered) do
      if #result.contacts>=12 then break end
      local summary=vrTracks.summary(entry.track,result.time)
      local guidance=entry.track.guidance
      if guidance then summary.guidance={status=guidance.status,headingDeg=guidance.headingDeg} end
      for _,job in pairs(receiver.jobs or {}) do
        if job.target==entry.name and (job.kind=="OWN" or job.kind=="PARTNER") then
          summary.tdoaRole=job.kind; summary.sharedBy=vrEsm.sharedBy(st,job,result.time)
        end
      end
      local contact={name=entry.name,displayName=entry.track.displayName,category=entry.track.category,
        selected=entry.selected,track=summary,northM=summary.northM,eastM=summary.eastM}
      -- Centre is carried once, alongside the bounded ellipse and latest ray.
      summary.northM=nil; summary.eastM=nil
      result.contacts[#result.contacts+1]=contact
      result.omitted=#ordered-#result.contacts
      if #vrJson(result)>3800 then result.contacts[#result.contacts]=nil end
    end
    result.omitted=#ordered-#result.contacts
    return vrJson(result)
  end
  -- Reuse the existing eligible-emitter scan and ordering. No coalition-wide
  -- position feed or gameplay calculations are added to the UI adapter.
  local eligible=vrUiTargets(unit,st)
  rangeNm=({[20]=true,[40]=true,[60]=true,[80]=true,[100]=true})[rangeNm] and rangeNm or 100
  if page and page>0 then
    for name,gm in pairs(eligible) do if (gm.minRangeNm or 1e9)>rangeNm then eligible[name]=nil end end
  end
  page=type(page)=="number" and page%1==0 and page>=1 and page<=1000 and page or 0
  filter=({ALL=true,EWR=true,SAM=true,SHORAD=true,SEA=true,OTHER=true})[filter] and filter or "ALL"
  if page and page>0 and filter~="ALL" then
    for name,gm in pairs(eligible) do if gm.uiCategory~=filter then eligible[name]=nil end end
  end
  local list=sortedTargetsForMenu(eligible,st)
  local result={version=1,available=true,unit=st.unitName,time=timer.getTime(),
                ownship=own,contacts={},total=#list,omitted=#list,page=page,filter=filter,rangeNm=rangeNm}
  local first=page>0 and (page-1)*8+1 or 1
  local last=page>0 and math.min(#list,first+7) or #list
  for index=first,last do
    local entry=list[index]
    local group=eligible[entry.targetName]
    local point=vrMapPoint(group and group.bestUnit)
    if point and #result.contacts<12 then
      local contact={name=entry.targetName,northM=point.northM,eastM=point.eastM,selected=entry.selected==true,category=group.uiCategory,heightFt=point.heightFt,displayName=group.uiDisplayName,parentGroup=group.parentGroup}
      result.contacts[#result.contacts+1]=contact
      result.omitted=#list-#result.contacts
      if #vrJson(result)>3800 then
        result.contacts[#result.contacts]=nil
        result.omitted=#list-#result.contacts
      end
    end
  end
  return vrJson(result)
end

local function vrDlinkLabel(name)
  local suffix=name:sub(#NAME_PREFIX+1):match("^%s*(.-)%s*$")
  return suffix~="" and suffix or name
end

local function vrDlinkFlight(label)
  local flight=label:match("^(%d+)%-[1-4]$")
  return flight and flight:gsub("^0+","")
end

local function vrDlinkLive(unit)
  if not safeExists(unit) then return false end
  local ok,live=pcall(function()
    local pilot=unit:getPlayerName()
    return type(pilot)=="string" and pilot~="" and unit:isActive() and unit:getLife()>0
  end)
  return ok and live
end

local function vrDlinkTarget(name,enemy)
  local emitter=Unit.getByName(name)
  if not safeExists(emitter) or emitter:getCoalition()~=enemy or not emitter:isActive()
    or emitter:getLife()<=0 or not unitIsEmitter(emitter) then return nil end
  local category=emitter:getGroup():getCategory()
  if category~=Group.Category.GROUND and category~=Group.Category.SHIP then return nil end
  local point=vrMapPoint(emitter)
  if point then
    point.name=name
    point.displayName=vrRadarLabel(emitter)
    point.category=vrSystemCategory({bestUnit=emitter})
    return point
  end
end

local function vrDlink(playerName,scope,slotUnit)
  local unit,own=vrFindPlayer(playerName,slotUnit)
  if not vrDlinkLive(unit) or (scope~="FLIGHT" and scope~="GLOBAL") then
    return vrJson({available=false})
  end
  local side,enemy=unit:getCoalition(),enemySideOf(unit)
  if not enemy then return vrJson({available=false}) end
  local flight=vrDlinkFlight(vrDlinkLabel(own.unitName))
  local result={version=1,available=true,unit=own.unitName,slotId=tostring(unit:getID()),
    missionGeneration=VR_MISSION_GENERATION,coalition=side,time=timer.getTime(),scope=scope,
    wingmen={},targets={},associations={},omittedTracks=0,omittedSelections=0}
  local peers={}
  for name in pairs(AEA.jammers) do
    if name~=own.unitName and name:sub(1,#NAME_PREFIX)==NAME_PREFIX and
        (scope=="GLOBAL" or (flight and flight==vrDlinkFlight(vrDlinkLabel(name)))) then
      local peer=Unit.getByName(name)
      if vrDlinkLive(peer) and peer:getCoalition()==side then peers[#peers+1]=name end
    end
  end
  table.sort(peers)
  local function fits()
    local json=vrJson(result)
    local _,escaped=json:gsub("[^A-Za-z0-9%-%._~]","")
    -- Leave room for the response header and growing omission counters.
    return #json<=3800 and #json+2*escaped<=8000
  end
  local selected={}
  for _,name in ipairs(peers) do
    local track=#result.wingmen<4 and vrAircraftPoint(Unit.getByName(name))
    local jammer=AEA.jammers[name]
    if track then
      track.id=name
      track.label=vrDlinkLabel(name)
      track.tx=jammer.xmit==true
      result.wingmen[#result.wingmen+1]=track
      if not fits() then result.wingmen[#result.wingmen]=nil; track=nil end
    end
    if not track then result.omittedTracks=result.omittedTracks+1 end
    for _,target in ipairs(jammer.manualOrder or {}) do
      if jammer.manualTargets and jammer.manualTargets[target] then
        if track then
          selected[#selected+1]={track=#result.wingmen,name=target}
        else
          result.omittedSelections=result.omittedSelections+1
        end
      end
    end
  end
  local indices,resolved={},{}
  for _,selection in ipairs(selected) do
    local name=selection.name
    local index=indices[name]
    local target
    if not index and #result.targets<12 and #result.associations<16 then
      if resolved[name]==nil then
        local ok,value=pcall(vrDlinkTarget,name,enemy)
        resolved[name]=ok and value or false
      end
      target=resolved[name]
      if target then
        index=#result.targets+1
        result.targets[index]=target
      end
    end
    if index and #result.associations<16 then
      local links=result.associations
      links[#links+1]={wingman=selection.track,target=index}
      if fits() then
        indices[name]=index
      else
        links[#links]=nil
        if target then result.targets[index]=nil end
        index=nil
      end
    else
      index=nil
    end
    if not index then result.omittedSelections=result.omittedSelections+1 end
  end
  if not fits() then return vrJson({available=false}) end
  return vrJson(result)
end

GROWLER_AEA_VR_API={
  slotIdentityVersion=1,
  version=1,
  missionVersion=VR_MISSION_VERSION,
  command=vrCommand,
  status=vrStatus,
  targets=vrTargets,
  map=vrMap,
  dlink=vrDlink,
}
if env and type(env.info)=="function" then
  env.info("[GrowlerAEA] Mission adapter v"..VR_MISSION_VERSION.." loaded (gameplay baseline v2.0; protocol v1)")
end
