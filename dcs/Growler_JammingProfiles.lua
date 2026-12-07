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
