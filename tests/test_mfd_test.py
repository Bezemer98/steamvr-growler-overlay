import hashlib
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

from lupa.lua51 import LuaRuntime

from scripts import mfd_test as patch


PROFILE = """
devices={GROWLER_MFD_TEST=42,HOTAS=13,MDI_LEFT=35,MDI_RIGHT=36}
MDI_commands={}
for i=1,20 do MDI_commands["MDI_PB_"..i]=3010+i end
hotas_commands={STICK_SENSOR_CONTROL_LEFT=3007,
    THROTTLE_DESIGNATOR_CONTROLLER_LEFT=3021,
    THROTTLE_DESIGNATOR_CONTROLLER_RIGHT=3022,
    THROTTLE_DESIGNATOR_CONTROLLER_UP=3019,
    THROTTLE_DESIGNATOR_CONTROLLER_DOWN=3020,
    THROTTLE_DESIGNATOR_CONTROLLER_DEPRESS=3023,
    THROTTLE_DESIGNATOR_CONTROLLER_HOR_AXIS=3044,
    THROTTLE_DESIGNATOR_CONTROLLER_VERT_AXIS=3043}
"""


class NativeDisplayTests(unittest.TestCase):
    def setUp(self):
        self.lua = LuaRuntime()
        self.g = self.lua.globals()
        self.lua.execute("""
            params = {LMDI_INDICATOR_INDEX=1, RMDI_INDICATOR_INDEX=2, AMPCD_INDICATOR_INDEX=3,
                      HUD_INDICATOR_INDEX=0}
            aircraft='EA-18G'
            function get_aircraft_type() return aircraft end
            function get_param_handle(name)
                return {get=function() return params[name] end, set=function(_,v) params[name]=v end}
            end
            events,indications,calls={},{},0
            log={INFO=1,write=function(_,_,line)table.insert(events,line)end}
            function make_default_activity(t) period=t end
            function list_indication(id) calls=calls+1; return indications[id] end
            function advance(n) for i=1,n do update() end end
        """)
        self.lua.execute((patch.SOURCE / "device.lua").read_bytes())

    def test_logging_is_bounded_and_follows_transfer(self):
        self.lua.execute("""
            post_initialize()
            assert(params.GRW_L_TEST_ENABLED==1)
            indications[1]="TDC_Line_Right private"
            advance(10)
            assert(calls==3)
            indications[1]="GRW_HSI_READY GRW_HSI_PRIORITY TDC_diamond_box private"
            advance(10)
            indications[1]="GRW_HSI_READY"
            indications[2]="TDC_diamond_box"
            advance(10)
            indications[2]=nil
            indications[3]="TDC_diamond_box"
            advance(10)
            indications[3]=nil
            indications[0]="TDC_priority_symbol"
            advance(10)
            indications[0]=nil
            indications[1]="GRW_HSI_READY GRW_HSI_PRIORITY"
            advance(310)
            assert(#events < 15 and calls < 750)
            release()
            local prior=calls
            advance(10)
            assert(calls==prior and params.GRW_L_TEST_ENABLED==0 and params.GRW_HSD_FOCUS==nil)
        """)
        trace = self.lua.eval("table.concat(events,'|')")
        for expected in ("LMDI=no_marker", "LMDI=HSI+priority+diamond", "LMDI=HSI RMDI=diamond",
                         "AMPCD=diamond", "HUD=dot", "LMDI=HSI+priority"):
            self.assertIn(expected, trace)
        self.assertNotIn("private", trace)

    def test_missing_telemetry_never_disables_overlay_or_assigns_focus(self):
        self.lua.execute("""
            post_initialize()
            params.LMDI_INDICATOR_INDEX=-1
            advance(6)
            params.LMDI_INDICATOR_INDEX=1
            function list_indication() error('private') end
            function get_cockpit_draw_argument_value() error('private') end
            advance(10)
            list_indication=nil
            advance(40)
            assert(params.GRW_L_TEST_ENABLED==1 and #events < 13)
        """)
        trace = self.lua.eval("table.concat(events,'|')")
        for expected in ("bad_index", "read_failed", "unavailable"):
            self.assertIn(expected, trace)
        self.assertNotIn("private", trace)
        self.assertNotIn("HSI+priority", trace)

    def test_other_airframes(self):
        for model in ("FA-18E", "FA-18F", "EA-18G-test", None):
            self.g.aircraft = model
            self.lua.execute("post_initialize(); advance(10); assert(params.GRW_L_TEST_ENABLED==0 and calls==0)")

    def test_layer_uses_hsi_main_and_native_priority_on_each_format(self):
        self.lua.execute("""
            function GetScale() return .000125 end
            PB_positions={}
            for i=1,20 do PB_positions[i]={i,0} end
            function addPlaceholderParam(n,p,parent,c,h)
                local values={GRW_L_TEST_ENABLED=enabled and 1 or 0,GRW_HSI_UPDATE=0,GRW_HSI_ACL=acl and 1 or 0,GRW_TRANSFER_LOCK=0,
                              GRW_ESM_OPEN=full,GRW_ESM_PRIORITY=priority and 1 or 0,GRW_LEFT_CURSOR=4,
                              GRW_EMIT_OPEN=emit,GRW_R_MAP_OPEN=rightOpen,GRW_QUALITY_LEVEL=3,GRW_GOAL_LEVEL=4,
                              GRW_MON_ALERT1=1,GRW_MON_ALERT2=0,GRW_MON_ALERT3=0,
                              GRW_FILTER_CURSOR=0,GRW_EMIT_ROW=2,GRW_EMIT_SELECTED=1}
                if c[1][1]=="move_left_right_using_parameter" then
                    assert(c[1][3]==GetScale() and c[2][3]==GetScale())
                    assert(c[2][1]=="move_up_down_using_parameter")
                    if h[4] then assert(c[4][3]==1) end
                    visible[n]=visible[parent]
                    return
                end
                local v=h[1]:match("^GRW_MAP_") and 1 or assert(values[h[1]])
                visible[n]=(not parent or visible[parent]) and v>c[1][3] and v<c[1][4]
            end
            function addPlaceholder(n,p,parent,c)
                if c[1][1]=="MPD_HSI_PB_Label_Main_PB_6_10" then visible[n]=visible[parent]; return end
                assert(c[1][1]=="TDC_assignedDisplay")
                visible[n]=visible[parent] and priority
            end
            function addStrokeTextParam(n,v,s,a,p,parent,c,h,f) visible[n]=visible[parent] end
            function addStrokeText(n,v,s,a,p,parent) visible[n]=visible[parent] end
            function addStrokeBox(n,w,h,a,p,parent) visible[n]=visible[parent] end
            function addStrokeLine(n,l,p,r,parent) visible[n]=visible[parent] end
        """)
        self.g.radar = self.lua.compile((patch.SOURCE / "radar.lua").read_bytes())
        self.g.draw = self.lua.compile((patch.SOURCE / "page.lua").read_bytes())
        self.lua.execute("""
            for _,display in ipairs({'MDI_left','MDI_right','AMPCD'}) do
                MDG_init_specifics=display..'_specifics.lua'
                for i=0,319 do
                    enabled=i%2==1
                    priority=i%4>=2
                    acl=i%8>=4
                    full=math.floor(i/8)%2
                    rightOpen=math.floor(i/16)%2
                    emit=math.floor(i/32)%5
                    local main=i<160 and full==0
                    visible={HSI_Main_Root_PB_1_5=main}
                    draw(); radar()
                    local left=display=='MDI_left' and enabled
                    assert((not not visible.GRW_EW_ALT)==(left and main and acl))
                    local open=left and full==1
                    local map=display=="MDI_right" and enabled and rightOpen==1
                    assert((not not visible.GRW_HSI_READY)==left)
                    assert((not not visible.GRW_HSI_PRIORITY)==(left and priority))
                    assert((not not visible.GRW_ESM_ENTRY)==(left and main and not acl))
                    assert((not not visible.GRW_MAP_HEADER)==map)
                    assert((not not visible.GRW_MAP_BAR1)==(map and priority))
                    assert((not not visible.GRW_LEFT_TITLE)==open)
                    assert((not not visible.GRW_BAR4_1)==(open and priority))
                    assert((not not visible.GRW_STEP_ON3_1)==(open and emit==0))
                    assert(not visible.GRW_STEP_ON4_1)
                    assert((not not visible.GRW_EMIT_BOX1)==(open and emit==1))
                    assert((not not visible.GRW_BARROW2_1)==(open and priority and emit==1))
                    assert((not not visible.GRW_DATA_KEY1)==(open and emit==2))
                    assert((not not visible.GRW_POD_TITLE)==(open and emit==3))
                    assert((not not visible.GRW_ALERT1)==(open and emit==4))
                    assert(not visible.GRW_ALERT2)
                end
            end
        """)

    def setup_esm(self):
        self.lua.execute("""
            forwarded={}
            function dispatch_action(d,c,v) table.insert(forwarded,{d,c,v}) end
            function tap(c) SetCommand(c,1); SetCommand(c,0) end
            function down(c) SetCommand(c,1) end
            function up(c) SetCommand(c,0) end
            entry="GRW_HSI_READY GRW_ESM_ENTRY"
            selected="GRW_HSI_READY GRW_HSI_PRIORITY TDC_diamond_box GRW_LEFT_TITLE"
            post_initialize()
            indications[1]=entry
        """)

    def test_bezel_and_hotas_have_exclusive_ownership(self):
        self.setup_esm()
        self.lua.execute("""
            tap(3213); assert(#forwarded==2 and forwarded[1][1]==35 and forwarded[1][2]==3023)
            tap(3201); assert(params.GRW_ESM_OPEN==1 and params.GRW_LEFT_CURSOR==4)
            indications[1]="GRW_HSI_READY GRW_LEFT_TITLE"
            tap(3106); assert(#forwarded==4 and forwarded[3][1]==13 and forwarded[3][2]==3023)
            tap(3207); tap(3220); tap(3211)
            assert(params.GRW_LEFT_CURSOR==20 and params.GRW_ESM_GOAL==0 and #forwarded==4)
            indications[1]=selected
            update(); assert(params.GRW_ESM_PRIORITY==1)
            SetCommand(3107,0.8); SetCommand(3107,0.9)
            assert(params.GRW_LEFT_CURSOR==17)
            tap(3106); assert(params.GRW_LEFT_CURSOR==17 and params.GRW_ESM_GOAL==0)
            SetCommand(3107,0); tap(3104); tap(3106)
            assert(params.GRW_LEFT_CURSOR==20 and #forwarded==4)
            tap(3209); assert(params.GRW_EMIT_OPEN==4 and params.GRW_ESM_MODE==0)
            tap(3217); assert(params.GRW_ESM_MODE==0 and params.GRW_ESM_GOAL==0)
            tap(3218); assert(params.GRW_ESM_OPEN==0 and #forwarded==4)
            tap(3218); assert(#forwarded==6 and forwarded[5][2]==3028)
        """)

    def test_mouse_entry_keyboard_exit_and_isolation_logging(self):
        self.setup_esm()
        self.lua.execute("""
            tap(3301)
            indications[1]=selected.." aircraft_Track_UP"
            advance(2)
            tap(3308); tap(3319)
            assert(params.GRW_ESM_MODE==0 and params.GRW_EMIT_OPEN==3)
            tap(3218)
            assert(#forwarded==0 and params.GRW_ESM_OPEN==0)
            tap(3301)
            assert(#forwarded==2 and forwarded[1][2]==3011)
        """)
        trace = self.lua.eval("table.concat(events,'|')")
        for expected in ("stock_visible", "source=mouse", "source=binding"):
            self.assertIn(expected, trace)

    def test_release_and_axis_pairing_across_transfer_and_page_loss(self):
        self.setup_esm()
        self.lua.execute("""
            down(3106); SetCommand(3108,0.7)
            indications[1]=entry.." GRW_HSI_PRIORITY"
            tap(3201); up(3106)
            assert(#forwarded==4 and forwarded[3][2]==3043 and forwarded[3][3]==0)
            assert(forwarded[4][2]==3023 and forwarded[4][3]==0)
            indications[1]=selected
            SetCommand(3108,0); SetCommand(3108,-0.8); down(3106)
            assert(params.GRW_LEFT_CURSOR==2 and params.GRW_ESM_GOAL==0)
            indications[1]="GRW_HSI_READY GRW_LEFT_TITLE"
            update(); up(3106)
            assert(#forwarded==5 and forwarded[5][3]==-0.8)
            SetCommand(3108,0); assert(forwarded[6][3]==0)
            indications[1]=nil; advance(2)
            assert(params.GRW_ESM_OPEN==0 and params.GRW_ESM_PRIORITY==0)
            tap(3201); assert(forwarded[7][2]==3011)
        """)

    def test_native_sa_and_hsi_submenus_keep_their_buttons(self):
        self.setup_esm()
        self.lua.execute("""
            for _,host in ipairs({"GRW_HSD_READY GRW_ESM_ENTRY GRW_HSD_PRIORITY", "GRW_HSI_READY MODE",
                                  "GRW_HSI_READY ACL_1_123 GRW_ESM_ENTRY", "TDC_diamond_box"}) do
                indications[1]=host
                local before=#forwarded
                tap(3201); tap(3304); tap(3213); tap(3106)
                assert(params.GRW_ESM_OPEN==0 and #forwarded==before+8)
                assert(forwarded[before+1][2]==3011 and forwarded[before+3][2]==3014)
            end
        """)

    def test_boxed_acl_moves_entry_to_free_pb7_only(self):
        self.setup_esm()
        self.lua.execute("""
            indications[1]="GRW_HSI_READY ACL_1_123"
            advance(5)
            assert(params.GRW_HSI_ACL==1 and params.GRW_HSI_UPDATE==0)
            indications[1]=indications[1].." GRW_EW_ALT"
            tap(3201); assert(#forwarded==2)
            tap(3307); assert(params.GRW_ESM_OPEN==1 and #forwarded==2)
            tap(3218)
            indications[1]=indications[1].." UPDT_1_456"
            tap(3207); assert(params.GRW_ESM_OPEN==0 and #forwarded==4 and params.GRW_HSI_UPDATE==1)
            indications[1]="GRW_HSI_READY ACL_1_123 INS GPS"
            tap(3207); assert(#forwarded==6)
            indications[1]=entry
            tap(3201); assert(params.GRW_ESM_OPEN==1)
        """)

    def test_hsi_both_buttons_occupied_short_and_long_press(self):
        self.setup_esm()
        self.lua.execute("""
            indications[1]="GRW_HSI_READY ACL_1_ UPDT_1_ GRW_EW_HOLD"
            tap(3207); assert(#forwarded==2 and forwarded[1][2]==3017)
            down(3307); advance(8); up(3307)
            assert(params.GRW_ESM_OPEN==1 and #forwarded==2)
            tap(3218); down(3207); indications[1]="SA"; advance(8); up(3207)
            assert(params.GRW_ESM_OPEN==0 and #forwarded==2)
        """)

    def test_conflicting_menu_nws_and_undesignate(self):
        self.setup_esm()
        self.lua.execute("""
            indications[1]=entry.." ACL_1_"
            tap(3201); assert(params.GRW_ESM_OPEN==0 and #forwarded==2)
            indications[1]=entry.." GRW_HSI_PRIORITY"
            tap(3201)
            function get_base_data() return {getWOW_LeftMainLandingGear=function()return wow end} end
            wow=1; tap(3109); assert(params.GRW_ESM_OPEN==1 and forwarded[3][2]==3013)
            wow=0; tap(3109); assert(params.GRW_ESM_OPEN==0 and #forwarded==4)
        """)

    def test_stock_gates_and_clickable_scope(self):
        self.lua.execute("""
            devices={GROWLER_MFD_TEST=83}
            function draw()
                Add({name='root'}); Add({name='child',parent_element='root'})
                Add({name='TDC_diamond_placeholder'})
            end
            function original(e) items[e.name]=e end
            Add=original
            function addPlaceholderParam(n,p,parent,c,h) assert(h[1]==(n=='gate' and 'GRW_ESM_OPEN' or 'GRW_R_MAP_OPEN')) end
        """)
        gate = (patch.SOURCE / 'stock.lua').read_text() + '\ngrowlerStock(draw,"gate")'
        for side in ('left','right'):
            self.lua.execute('items={}')
            self.g.MDG_init_specifics = f'MDI_{side}_specifics.lua'
            self.lua.execute(gate)
            self.lua.execute("""assert(items.child.parent_element=='root' and
                                   not items.TDC_diamond_placeholder.parent_element and Add==original)""")
            self.assertEqual(self.g['items'].root.parent_element, 'gate' if side=='left' else None)
            self.lua.execute(gate.replace('"gate"', '"GRW_STOCK_RDR_AA"'))
            self.assertEqual(self.g['items'].root.parent_element, 'GRW_STOCK_RDR_AA' if side=='right' else None)
        for aircraft in ('EA-18G','FA-18E'):
            self.g.aircraft = aircraft
            self.lua.execute('elements={}; for i=54,98 do elements["pnt_"..i]={device=i>=79 and 36 or 35} end')
            self.lua.execute((patch.SOURCE/'clickable.lua').read_bytes())
            self.assertEqual(self.g.elements.pnt_98.device, 83 if aircraft=="EA-18G" else 36)
            self.assertEqual(self.g.elements.pnt_57.device, 83 if aircraft=='EA-18G' else 35)
            if aircraft=='EA-18G':
                self.lua.execute('assert(elements.pnt_57.action[1]==3304 and elements.pnt_72.stop_action[1]==3318)')

    def setup_bridge(self):
        self.lua.execute("""
            now=1800000000; base=""; ready=true; running=true; lastReply=now
            state={esm={task="FOCUS",goal="Q4"},xmit=true,unit="EA-18G",commandContext="first",
                   esmSettingsVersion=4,esmSettingsTransportVersion=4}
            uiReady=true; hsd={}; lastAccepted=1; commands={}
            function command(action,value)
                commands[#commands+1]=action.."="..value
                return true
            end
            function tap(id) SetCommand(id,1); SetCommand(id,0) end
            function frame()
                now=now+0.2
                hook.onSimulationFrame()
                update()
            end
            function sync()
                advance(4); frame()
            end
            io=nil; LockOn_Options=nil
            hook={onSimulationFrame=function()frames=(frames or 0)+1 end,onSimulationStop=function()stopped=true end}
            socket={gettime=function()return now end,udp=function()
                return {settimeout=function()return true end,close=function()end,
                    setpeername=function(_,ip) return ip=="127.0.0.1" end,
                    setsockname=function(_,ip) return ip=="127.0.0.1" end,
                    send=function(_,v) request=v; return #v end,
                    receivefrom=function()local v=request; request=nil; return v,"127.0.0.1",32123 end,
                    sendto=function(_,v) reply=v; return #v end,
                    receive=function()local v=reply; reply=nil; return v end}
            end}
            package.loaded.socket=socket
        """)
        config = "55555 " + "a"*64
        for name in ("device.lua", "ew_panel.lua"):
            template = (patch.SOURCE / name).read_bytes()
            self.lua.execute(patch.configured(template, config))
            for bad in (None, "55555 1", "11111 " + "a"*64, config + '"'):
                with self.assertRaises(ValueError):
                    patch.configured(template, bad)

    def setup_slots(self):
        self.setup_bridge()
        self.lua.execute("""
            local e=state.esm
            e.focusSlots={"NONE","NONE"}
            e.tdoaSlots={{id="NONE"},{id="NONE"}}
            e.sharing="FLIGHT"; e.plan="ALL"; e.sector="ALL"
            e.options={{id="T11",family="T11"},{id="T12",family="T12"}}
            e.watchIds={}; e.choicesPage=1; e.choicesTotal=2
            state.transmitterFilters=true
            targets={{name="a",track={id="T11"},category="EWR",rangeNm=90},
                     {name="b",track={id="T12"},category="SAM",rangeNm=40}}
            function pollStatus()
                lastReply=now; lastAccepted=lastAccepted+1
                advance(4); frame()
            end
            post_initialize()
            indications[1]="GRW_HSI_READY GRW_ESM_ENTRY GRW_HSI_PRIORITY"
            update(); hook.onSimulationFrame(); update()
            tap(3201); tap(3216)
            indications[1]="GRW_HSI_READY GRW_LEFT_TITLE GRW_HSI_PRIORITY"
            tap(3106); frame()
            assert(hsd.emitter=="a")
            tap(3216); tap(3207)
            indications[1]="GRW_HSI_READY GRW_LEFT_TITLE GRW_HSI_PRIORITY"
            assert(params.GRW_EMIT_OPEN==0)
        """)

    def test_focus_assign_transfer_release_and_reorder(self):
        self.setup_slots()
        self.lua.execute("""
            tap(3106); frame()
            assert(commands[1]=="esm_focus1=T11" and params.GRW_EMIT_LINE8=="NONE")
            state.esm.focusSlots[1]="T11"; pollStatus()
            assert(params.GRW_EMIT_LINE8=="T11" and params.GRW_ESM_FEEDBACK==4)
            tap(3202); frame()
            assert(#commands==1 and params.GRW_ESM_FEEDBACK==9)
            tap(3216); tap(3203); frame()
            tap(3102); assert(params.GRW_EMIT_OPEN==0)
            tap(3302); targets[1],targets[2]=targets[2],targets[1]; frame()
            assert(commands[2]=="esm_focus2=T12")
            state.esm.focusSlots[2]="T12"; pollStatus()
            assert(params.GRW_EMIT_LINE9=="T12")
            tap(3219); tap(3204); frame()
            assert(commands[3]=="esm_focus1=NONE")
            state.esm.focusSlots[1]="NONE"; pollStatus()
            assert(params.GRW_EMIT_LINE8=="NONE" and params.GRW_EMIT_LINE9=="T12")
            tap(3210)
            assert(params.GRW_EMIT_OPEN==2)
        """)

    def test_slot_lookup_requires_fresh_matching_track(self):
        self.setup_slots()
        self.lua.execute("""
            local e=state.esm
            e.options={}; e.choicesTotal=6
            tap(3204); frame()
            assert(commands[1]=="esm_page=2")
            pollStatus(); assert(#commands==1)
            e.choicesPage=2; e.options={{id="T11"}}; pollStatus()
            assert(commands[2]=="esm_focus1=T11")
            now=now+5.1; pollStatus(); pollStatus()
            assert(#commands==2 and params.GRW_EMIT_LINE8=="NONE")
            tap(3204); targets[1].track.id="T22"; frame()
            assert(#commands==2)
            pollStatus()
            tap(3204); frame()
            assert(commands[3]=="esm_page=1")
            state.commandContext="new"; e.choicesPage=1; e.options={{id="T22"}}
            pollStatus(); assert(#commands==3)
            tap(3204); frame(); assert(#commands==3)
        """)

    def test_tdoa_second_slot_after_events_and_release(self):
        self.setup_slots()
        self.lua.execute("""
            local e=state.esm
            e.eventPage=2; e.options={}
            tap(3214); frame()
            assert(commands[1]=="esm_events=0")
            e.eventPage=0; e.options={{id="T11"}}; pollStatus()
            assert(commands[2]=="esm_tdoa2=T11")
            e.tdoaSlots[2].id="T11"; pollStatus()
            assert(params.GRW_EMIT_LINE11=="T11")
            tap(3219); tap(3214); frame()
            assert(commands[3]=="esm_tdoa2=NONE")
            e.tdoaSlots[2].id="NONE"; pollStatus()
            assert(params.GRW_EMIT_LINE11=="NONE")
            tap(3219); tap(3216); tap(3216)
            assert(params.GRW_PB19=="CLR")
            tap(3210); tap(3202); now=now+5; pollStatus(); tap(3202)
            assert(#commands==3 and params.GRW_ESM_FEEDBACK==10)
        """)

    def test_tdoa_sharing_and_filters(self):
        self.setup_slots()
        self.lua.execute("""
            local e=state.esm
            tap(3105); tap(3105); tap(3106); frame()
            assert(commands[1]=="esm_tdoa1=T11")
            e.tdoaSlots[1].id="T11"; pollStatus()
            tap(3210); tap(3202); assert(params.GRW_ESM_FEEDBACK==10 and #commands==1)
            tap(3202); frame(); assert(commands[2]=="esm_share=OFF")
            e.sharing="OFF"; e.tdoaSlots[1].id="NONE"; pollStatus()
            tap(3207); tap(3214); frame(); assert(params.GRW_ESM_FEEDBACK==7 and #commands==2)
            tap(3210); tap(3204); frame(); assert(commands[3]=="esm_plan=EWR")
            e.plan="EWR"; pollStatus()
            tap(3203); frame(); assert(commands[4]=="esm_sector=FORWARD")
            e.sector="FORWARD"; pollStatus()
            tap(3212); frame(); assert(commands[5]=="esm_watch_set=T11")
            e.watchIds={"T11"}; e.plan="CUSTOM"; pollStatus()
            assert(params.GRW_EMIT_LINE17=="1 / 8")
            tap(3216); tap(3216); tap(3104); tap(3106); frame()
            assert(hsd.filter=="EWR" and params.GRW_EMIT_LINE3==" ")
            tap(3219); frame()
            assert(hsd.emitterRange==80 and params.GRW_EMIT_LINE7=="NO CONTACTS")
        """)

    def installed_panel(self):
        from tests.test_native_panel_lua import NativePanelLuaTests

        class InstalledPanel(NativePanelLuaTests):
            def load_hook(self):
                self.lua.execute("now=1800000000")
                panel = patch.patch_panel(Path("dcs/Growler_NativePanel.lua").read_bytes())
                self.lua.execute(patch.configured(panel, "55555 " + "b"*64))
                self.lua.execute("""
                    package.loaded.socket.udp=function() return {
                        settimeout=function()return true end, setsockname=function()return true end,
                        receivefrom=function()local v=message; message=nil; return v,"127.0.0.1",sourcePort or 43210 end,
                        sendto=function(_,v)displayReply=v; return #v end}
                    end
                """)

        panel = InstalledPanel()
        panel.setUp()
        return panel

    def test_emit_waypoint_native_hook_rechecks_track_slot_and_cancels(self):
        panel = self.installed_panel()
        status = panel.jamming_status(unit="Growler", commandContext="pilot", waypointExport=True,
                                       waypointEstimateVersion=1, **panel.esm_status())
        track = dict(id="T11",quality=4,age=1,state="FRESH",northM=100,eastM=200,latitude=35,longitude=40)
        target = dict(name="Radar A",displayName="Radar",rangeNm=42,track=track)
        jet = dict(available=True,busy=False)
        g = panel.lua.globals()
        ticket = 0

        def send(field, pick=0, repeat=None):
            nonlocal ticket
            g.now += .25
            g.message = repeat or f"{'b'*64} {round(g.now*1000)} {ticket} {field} {pick} 0"
            raw = g.message
            g.displayReply = None
            panel.update(status=status, targets=[target], jet=jet)
            ticket = int(g.displayReply.split()[4])
            return raw

        def transfers():
            return [r for r in panel.requests if r.get('kind') in ('jet_send','jet_cancel')]

        send(0)
        send(6,1)
        self.assertIn("~READY",g.displayReply)
        for key,bad in (("quality",1),("age",16),("latitude",None)):
            original=track[key]
            track[key]=bad
            send(40,1)
            self.assertNotIn("~READY",g.displayReply)
            track[key]=original
        send(40,2)
        jet["available"]=False
        send(40,1)
        jet["available"]=True
        self.assertFalse(transfers())
        packet=send(47,1)
        self.assertEqual(len(transfers()),1)
        self.assertEqual(transfers()[0]["waypoint_start"],58)
        self.assertEqual(list(transfers()[0]["value"].values()),["Radar A"])
        self.assertIn("~BUSY",g.displayReply)
        jet["busy"]=True
        send(47,1,packet)
        send(40,1)
        send(48)
        self.assertIn("~STOPPING",g.displayReply)
        send(48)
        self.assertEqual([r["kind"] for r in transfers()],["jet_send","jet_cancel"])
        jet.update(busy=False,message="Transfer stopped")
        send(0)
        self.assertIn("~STOPPED / CHECK JET",g.displayReply)

    def test_emit_waypoint_confirm_handoff_and_hotas(self):
        self.setup_slots()
        self.lua.execute("""
            state.waypointExport=true; state.waypointEstimateVersion=1
            targets[1].track={id="T11",quality=3,age=2,northM=100,latitude=35,longitude=40}
            hsd.jetAvailable=true
            sequence=0
            function send(kind,action,names)
                sequence=sequence+1
                assert(kind=="jet_send" and #names==1 and names[1]=="a" and hsd.jetStart==51)
            end
            function render() end
            tap(3216); indications[1]="GRW_HSI_READY GRW_LEFT_TITLE GRW_HSI_PRIORITY"
            indications[2]="GRW_R_READY"
            tap(3206); pollStatus()
            for i=1,8 do tap(3212) end
            assert(params.GRW_PB12=="WPT 51")
            tap(3315); assert(params.GRW_PB15=="CONFIRM" and sequence==0)
            tap(3214); assert(params.GRW_PB15=="SEND F18")
            tap(3215); targets[1].track.id="T22"; pollStatus()
            assert(params.GRW_PB15=="SEND F18" and sequence==0)
            tap(3103); tap(3103)
            assert(params.GRW_FILTER_CURSOR==4)
            tap(3106); assert(params.GRW_PB15=="CONFIRM")
            tap(3106); frame()
            assert(params.GRW_R_MAP_OPEN==0 and sequence==1 and hsd.jetBusy)
            assert(params.GRW_JET_INFO:find("HANDS OFF"))
            assert(params.GRW_TRANSFER_LOCK==1 and params.GRW_PB14=="CANCEL" and params.GRW_PB13==" ")
            tap(3215); pollStatus(); assert(sequence==1)
            hsd.jetBusy=false; hsd.jetMessage="ENTERED (not read-back verified): WPT 51"
            pollStatus()
            assert(params.GRW_JET_INFO=="ENTERED / VERIFY IN JET" and #commands==0)
        """)

    def test_operate_native_hook_uses_panel_commands(self):
        panel = self.installed_panel()
        status = panel.jamming_status(unit="Growler", commandContext="pilot", **panel.esm_status())
        target = dict(name="Radar", band="X", jamSupported=True,
                      track=dict(id="T11",quality=4,age=1,state="FRESH"))
        ticket = 0

        def send(field, pick):
            nonlocal ticket
            g = panel.lua.globals()
            g.now += .25
            g.message = f"{'b'*64} {round(g.now*1000)} {ticket} {field} {pick} 0"
            g.displayReply = None
            panel.update(status=status, targets=[target])
            parts = g.displayReply.split()
            ticket = int(parts[4])
            return int(parts[5])

        self.assertEqual(send(0,0), 0)
        self.assertIn("!P3,ALQ249_MID",panel.lua.globals().displayReply)
        self.assertEqual(send(6,1), 0)
        self.assertEqual(send(36,1), 1)
        self.assertEqual(panel.requests[-1]["action"],"pod_target")
        self.assertEqual(panel.requests[-1]["value"],"P3:1:T11")
        status["jammingPods"][0]["channels"]=[["T11","Radar","JAMMED",4]]
        self.assertEqual(send(0,0), 4)
        self.assertEqual(send(37,1), 9)
        self.assertEqual(send(36,2), 11)
        self.assertEqual(send(32,3), 2)
        status["lockoutSeconds"]=5
        self.assertEqual(send(35,1), 2)
        status["lockoutSeconds"]=0
        self.assertEqual(send(35,1), 1)
        self.assertEqual(panel.requests[-1]["action"],"xmit")
        self.assertEqual(panel.requests[-1]["value"],"ON")

    def test_operate_poll_overtakes_duplicate_and_confirmed_replies(self):
        self.setup_slots()
        self.lua.execute("""
            local pod={id="P6",type="ALQ99_LOW",mode="BARRAGE",role="ATTACK",band="L_S",
                       power="LOW",heat=33,capacity=2,channels={}}
            state.jammingVersion=1; state.jammingTransportVersion=1
            state.podAssignmentVersion=1; state.podAssignmentTransportVersion=1
            state.jammingPods={pod}
            jamming={bands={},editable=function() return true end, allowed=function() return true end,
                     reason=function() return "IN P3 / CH1" end, pod=function() return pod end}
            state.esm.available=1; state.esm.testReceiver={live=true}; state.esm.tdoaUsed=0
            pollStatus(); tap(3208)
            indications[1]="GRW_HSI_READY GRW_LEFT_TITLE GRW_HSI_PRIORITY"
            tap(3220)
            local write=request
            -- A scheduled status request is already in flight before the
            -- panel's immediate DUPLICATE reply reaches the indicator.
            update()
            local poll=request
            assert(write~=poll)
            request=write; now=now+.2; hook.onSimulationFrame()
            assert(reply:find(" 9 NONE,"))
            request=poll; update()
            assert(params.GRW_ESM_FEEDBACK==1)
            frame()
            assert(params.GRW_ESM_FEEDBACK==9 and #commands==0)
            tap(3214); frame()
            assert(commands[1]=="pod_power=P6:NORM")
            pod.power="NORM"; lastAccepted=lastAccepted+1; lastReply=now
            advance(4); now=now+.2; hook.onSimulationFrame()
            assert(reply:find(" 4 NONE,"))
            reply=nil
            advance(4); frame()
            assert(params.GRW_ESM_FEEDBACK==4 and params.GRW_POD_BAND:find("NORM") and #commands==1)
            assert(table.concat(events,"|"):find("TDOA partners=1 sharing=FLIGHT sim=true slots=0",1,true))
            -- Another selection must not inherit the cached success.
            tap(3220); frame(); assert(params.GRW_ESM_FEEDBACK==9)
            assert(#commands==1)
        """)

    def test_operate_cached_result_is_bound_to_sender_and_pilot(self):
        panel = self.installed_panel()
        status = panel.jamming_status(unit="Growler", commandContext="pilot", **panel.esm_status())
        g = panel.lua.globals()
        def send(field, proof):
            g.now += .25
            g.message = f"{'b'*64} {round(g.now*1000)} {proof} {field} 3 0"
            panel.update(status=status)
            return list(map(int, g.displayReply.split()[1:6]))
        ticket = send(0,0)[3]
        blocked = send(32,ticket)
        self.assertEqual(blocked[4],2)
        self.assertEqual(send(0,blocked[0]+1)[4],0)
        self.assertEqual(send(0,blocked[0])[4],2)
        status['commandContext']='other'
        self.assertEqual(send(0,blocked[0])[4],0)
        blocked = send(32,send(0,0)[3])
        g.sourcePort=43211
        self.assertEqual(send(0,blocked[0])[4],0)

    def test_operate_bezel_tdc_selection_confirmation_and_stale(self):
        self.setup_slots()
        self.lua.execute("""
            local a={id="P3",type="ALQ99_HIGH",mode="BARRAGE",role="ATTACK",band="C",
                     power="LOW",heat=33,capacity=2,channels={}}
            local b={id="P6",type="ALQ99_LOW",mode="DECEPTION",role="PROTECT",band="L_S",
                     power="HIGH",heat=0,capacity=1,channels={}}
            state.jammingVersion=1; state.jammingTransportVersion=1
            state.podAssignmentVersion=1; state.podAssignmentTransportVersion=1
            state.jammingPods={a,b}
            jamming={bands={ALQ99_HIGH={"C","X","KU"}},editable=function() return true end,
                     allowed=function() return true end,reason=function() end,identity=function(p) return p.id end,
                     pod=function(id) return id=="P3" and a or b end}
            pollStatus(); tap(3308)
            indications[1]="GRW_HSI_READY GRW_LEFT_TITLE GRW_HSI_PRIORITY"
            assert(params.GRW_EMIT_OPEN==3 and params.GRW_POD_TITLE=="P3   ALQ99 HIGH   1/2")
            indications[2]="GRW_R_READY"
            tap(3206)
            indications[1]="GRW_HSI_READY GRW_LEFT_TITLE"
            indications[2]="GRW_R_READY GRW_R_PRIORITY GRW_MAP_HEADER"
            tap(3103); tap(3106)
            assert(params.GRW_MAP_CX==48 and params.GRW_LEFT_CURSOR==4 and #commands==0)
            indications[1]=indications[1].." GRW_HSI_PRIORITY"
            indications[2]="GRW_R_READY GRW_MAP_HEADER"
            tap(3106); assert(params.GRW_POD_TITLE:find("P6") and params.GRW_POD_BAND:find("FIXED"))
            tap(3216); tap(3102); assert(params.GRW_EMIT_OPEN==3)
            tap(3204); tap(3105); tap(3106); frame()
            assert(commands[1]=="pod_band=P3:X" and params.GRW_POD_BAND:find("^C "))
            a.band="X"; pollStatus(); assert(params.GRW_POD_BAND:find("^X ") and params.GRW_ESM_FEEDBACK==4)
            tap(3217); frame(); assert(commands[2]=="pod_target=P3:2:T11")
            a.channels[2]={"T11","Radar","JAMMED"}; jamming.pending=nil; pollStatus()
            assert(params.GRW_CHANNEL2:find("T11   JAMMED"))
            tap(3219); tap(3217); frame(); assert(commands[3]=="pod_target=P3:2:NONE")
            a.channels[2]={""}; jamming.pending=nil; pollStatus()
            state.jammingPods={b,a}; tap(3214); frame()
            assert(#commands==3 and params.GRW_POD_TITLE:find("P3   ALQ99 HIGH   2/2"))
            tap(3214); frame(); assert(commands[4]=="pod_power=P3:NORM")
            now=now+7; pollStatus(); pollStatus(); assert(#commands==4)
            tap(3207); assert(params.GRW_EMIT_OPEN==0)
            tap(3102); tap(3102); tap(3102); tap(3102); tap(3102); tap(3106); assert(params.GRW_EMIT_OPEN==3)
            now=now+2; advance(1); assert(params.GRW_POD_TITLE=="NO POD")
        """)

    def setup_engagement(self):
        self.setup_bridge()
        self.g.tactical = self.lua.execute((patch.SOURCE.parent / "Growler_TacticalMap.lua").read_bytes())
        self.lua.execute("""
            local e=state.esm
            e.focusSlots={"NONE","NONE"}; e.tdoaSlots={{id="NONE"},{id="NONE"}}
            e.options={{id="T11"},{id="T12"}}; e.sharing="FLIGHT"; e.available=1
            targets={{name="a",band="X",category="EWR",northM=100,eastM=100,
                      track={id="T11",quality=3,state="FRESH",age=1,northM=100,latitude=35,longitude=40}},
                     {name="b",band="C",category="SAM",northM=900,eastM=200,track={id="T12",quality=4}}}
            hsd={rangeIndex=3,dlinkScope="FLIGHT",declutter="NORMAL",filter="SAM",jetAvailable=true}
            mapData={available=true,version=2,trackVersion=1,
                     ownship={northM=0,eastM=0,headingDeg=0},contacts=targets}
            pod={id="P3",type="ALQ249_MID",mode="BARRAGE",role="ATTACK",band="X",
                 power="NORM",heat=33,capacity=2,channels={}}
            state.xmit=false; state.jammingVersion=1; state.jammingTransportVersion=1
            state.waypointExport=true; state.waypointEstimateVersion=1
            state.podAssignmentVersion=1; state.podAssignmentTransportVersion=1
            state.jammingPods={pod}
            jamming={editable=function() return true end, identity=function(p) return p.id end,
                     reason=function() end, pod=function() return pod end}
            function confirm()
                lastReply=now; lastAccepted=lastAccepted+1; advance(4); frame()
            end
            post_initialize()
            indications[1]="GRW_HSI_READY GRW_ESM_ENTRY"
            indications[2]="GRW_R_READY GRW_R_PRIORITY"
            tap(3201); tap(3206)
            indications[1]="GRW_HSI_READY GRW_LEFT_TITLE"
            confirm()
            assert(params.GRW_EMIT_OPEN==0 and params.GRW_MAP_COUNT==2)
            tap(3412); frame()
            assert(hsd.emitter=="a" and params.GRW_LEFT_SEL:find("T11") and #commands==0)
            indications[1]=indications[1].." GRW_HSI_PRIORITY"
            indications[2]="GRW_R_READY"
            update()
        """)

    def test_hsd_build_jam_monitor_rebuild_preserves_assignment(self):
        self.setup_engagement()
        self.lua.execute("""
            assert(params.GRW_QUALITY=="Q3" and params.GRW_OBJECTIVE=="GOAL Q4")
            assert(params.GRW_EMIT_SELECTED==0 and params.GRW_JET_INFO=="CHECK EMIT FILTERS")
            tap(3213); assert(#commands==0 and params.GRW_PB13==" ")
            tap(3106); frame()
            assert(commands[1]=="esm_focus1=T11")
            state.esm.focusSlots[1]="T11"; targets[1].track.quality=4; confirm()
            assert(params.GRW_QUALITY=="Q4" and params.GRW_BUILD_HINT=="GOAL MET")
            tap(3208); assert(params.GRW_POD_TITLE:find("P3") and params.GRW_PB13=="TX")
            tap(3220); frame()
            assert(commands[2]=="pod_target=P3:1:T11" and not state.xmit)
            pod.channels[1]={"T11","Radar","STANDBY",4}; jamming.pending=nil; confirm()
            tap(3213); frame()
            assert(commands[3]=="xmit=ON" and params.GRW_EMIT_OPEN==3)
            state.xmit=true; pod.channels[1][3]="JAMMED"; confirm()
            assert(params.GRW_EMIT_OPEN==4 and params.GRW_MON_LINE1:find("33%% HEAT"))
            assert(params.GRW_MON_DETAIL1:find("JAMMED") and params.GRW_MON_ALERT1==0)
            tap(3412); frame()
            assert(hsd.emitter=="b" and params.GRW_MON_LINE1:find("T11"))
            assert(params.GRW_LEFT_SEL:find("T12") and #commands==3)
            pod.channels[1][3]="REACQ"; pod.channels[1][4]=0; confirm()
            assert(params.GRW_MON_DETAIL1:find("REACQ") and params.GRW_MON_ALERT1==0)
            assert(params.GRW_PB19==" ")
            pod.channels[1][3]="Q3 REQUIRED"; pod.channels[1][4]=2; targets[1].track.quality=2; confirm()
            assert(params.GRW_MON_ALERT1==1 and params.GRW_PB19=="ESM")
            tap(3219); frame()
            assert(hsd.emitter=="a" and params.GRW_QUALITY=="Q2" and params.GRW_EMIT_OPEN==0)
            assert(params.GRW_BUILD_STATUS=="P3 CH1 HELD" and params.GRW_R_MAP_OPEN==1)
            assert(#commands==3 and pod.channels[1][1]=="T11" and state.xmit)
            tap(3213); frame(); assert(commands[4]=="xmit=OFF")
            state.xmit=false; confirm(); tap(3213); frame(); assert(#commands==4)
        """)

    def test_data_filters_and_tdoa_goal_keep_hsd_inspection(self):
        self.setup_engagement()
        self.lua.execute("""
            state.transmitterFilters=true
            tap(3212); frame(); assert(commands[1]=="esm_tdoa1=T11")
            state.esm.tdoaSlots[1].id="T11"; confirm()
            assert(params.GRW_GOAL_LEVEL==5 and params.GRW_PB17=="Q4")
            tap(3210); tap(3214); frame()
            assert(hsd.filter=="SHORAD" and params.GRW_EMIT_LINE7=="NO CONTACTS")
            tap(3215); frame()
            assert(hsd.emitterRange==80 and params.GRW_LEFT_SEL:find("T11") and #commands==1)
            tap(3216); assert(params.GRW_EMIT_OPEN==0 and params.GRW_R_MAP_OPEN==1)
            tap(3219); tap(3212); frame(); assert(commands[2]=="esm_tdoa1=NONE")
            state.esm.tdoaSlots[1].id="NONE"; confirm()
            assert(params.GRW_GOAL_LEVEL==4)
        """)

    def test_monitor_pages_recall_and_protect_controls(self):
        self.setup_engagement()
        self.lua.execute("""
            state.xmit=true
            pod.channels={{"T11","Radar","REACQ",3},{"T12","Other","MASKED",4}}
            state.jammingPods[2]={id="P6",type="ALQ249_MID",mode="DECEPTION",role="PROTECT",
                band="X",power="LOW",heat=12,capacity=2,channels={{"","","READY"},{"","","RECHARGE 2s"}}}
            confirm()
            tap(3209)
            assert(params.GRW_MON_ALERT2==1 and params.GRW_MON_LINE3:find("AUTO"))
            tap(3203); frame()
            assert(hsd.emitter=="b" and #commands==0 and params.GRW_EMIT_OPEN==4)
            tap(3220); assert(params.GRW_MON_DETAIL1:find("RECHARGE") and params.GRW_PB4==" ")
            tap(3208); tap(3204)
            assert(params.GRW_POD_HINT=="AUTOMATIC PROTECTION")
            assert(params.GRW_PB20==" " and params.GRW_PB17==" " and params.GRW_PB2==" ")
            tap(3220); tap(3217); tap(3202); frame(); assert(#commands==0)
            tap(3216); tap(3216); assert(params.GRW_EMIT_OPEN==3)
            tap(3210); tap(3216); assert(params.GRW_EMIT_OPEN==3)
            tap(3209); tap(3208); tap(3207); assert(params.GRW_R_MAP_OPEN==1)
        """)

    def test_stop_on_every_page_never_starts_tx_or_sends_waypoint(self):
        for pb in (7, 8, 9, 10, 16):
            with self.subTest(page=pb):
                self.setUp()
                self.setup_engagement()
                self.lua.execute(f"""
                    state.xmit=true; confirm(); tap({3200+pb})
                    assert(params.GRW_PB13=="STOP")
                    tap(3213); frame()
                    assert(commands[1]=="xmit=OFF" and #commands==1)
                    state.xmit=false; confirm()
                    if {pb}~=8 then tap(3213); frame(); assert(#commands==1) end
                """)

    def test_dense_emit_payload_preserves_hsd_and_whole_strokes(self):
        self.setup_engagement()
        self.lua.execute("""
            hsd.filter="ALL"
            for i=3,100 do
                targets[i]={name="test"..i,displayName=string.rep("A",16),band="X",
                    track={id="T123456"..i,quality=4,latitude=35,longitude=40,rangeNm=123.4}}
            end
            tactical.scene=function()
                local scene={available=true,rangeNm=25,markers={},lines={},labels={}}
                for i=1,170 do scene.lines[i]={role="own",x1=0,y1=0,x2=620,y2=462} end
                for i=1,12 do
                    scene.markers[i]={name="test"..(i+2),x=310,y=230,track={id="T1234"}}
                end
                return scene
            end
            lastReply=now; advance(4); now=now+.2; hook.onSimulationFrame()
            assert(#reply<=8192 and not reply:find("#WAIT"))
            assert(#reply:match("|(%d*)$")%12==0)
            update()
            assert(params.GRW_MAP_COUNT==12 and params.GRW_EMIT_LINE7:find("100 CONTACTS"))
        """)

    def test_friend_tags_on_min_are_separate_from_emitter_stepping(self):
        self.setup_engagement()
        self.lua.execute("""
            hsd.dlink={available=true,scope="FLIGHT",targets={},associations={},wingmen={
              {id="wing",label="1-2",northM=1852,eastM=3704,headingDeg=70,tx=true}}}
            confirm()
            assert(params.GRW_MAP_FRIEND1==1 and params.GRW_MAP_TAG1=="F/1-2")
            assert(params.GRW_MAP_COUNT==2)
            tap(3413); frame(); assert(hsd.emitter=="b")
            tap(3412); frame(); assert(hsd.emitter=="a")
            tap(3404); frame(); assert(params.GRW_MAP_DETAIL:find("DL 1%-2"))
            tap(3420); frame(); assert(params.GRW_MAP_FRIEND1==0)
            assert(#commands==0)
        """)

    def test_stale_recall_and_stop_are_not_retargeted(self):
        self.setup_engagement()
        self.lua.execute("""
            state.xmit=true; pod.channels={{"T12","Radar","Q3 REQUIRED",2}}
            confirm(); tap(3209); tap(3219)
            pod.channels[1][1]="T11"; frame()
            assert(params.GRW_EMIT_OPEN==4 and params.GRW_ESM_FEEDBACK==2)
            tap(3213); state.xmit=false; frame()
            assert(#commands==0 and params.GRW_ESM_FEEDBACK==2)
            now=now+2; advance(2)
            assert(params.GRW_MON_LINE1==" " and params.GRW_LEFT_SEL=="SEL  NONE")
        """)

    def test_patched_native_hook_requests_and_expires_hidden_map(self):
        panel = self.installed_panel()
        self.assertFalse(panel.requests[-1]["map_visible"])
        panel.lua.execute("""
            now=now+.25
            message=string.rep("b",64).." 1800000000250 0 0 0 1"
        """)
        panel.update(status={"unit":"Growler","esm":{"task":"FOCUS","goal":"Q4"}},
                     tactical={"available":True,"ownship":{"northM":0,"eastM":0,"headingDeg":45},
                               "contacts":[{"name":"Radar","northM":18520,"eastM":0}]})
        self.assertIn("#50,0,NORMAL,FLIGHT", panel.lua.globals().displayReply)
        panel.lua.execute("now=now+.3; hook.onSimulationFrame()")
        self.assertTrue(panel.requests[-1]["map_visible"])
        self.assertEqual(panel.requests[-1]["dlink_scope"], "FLIGHT")
        panel.lua.execute("now=now+1.4; hook.onSimulationFrame()")
        self.assertFalse(panel.requests[-1]["map_visible"])
        self.assertEqual(panel.requests[-1]["dlink_scope"], "OFF")

    def test_dual_priority_and_independent_hosts(self):
        self.setup_esm()
        self.lua.execute("""
            tap(3201); indications[1]=selected
            tap(3206); assert(params.GRW_R_MAP_OPEN==0)
            tap(3506); assert(forwarded[1][1]==36 and forwarded[1][2]==3016 and forwarded[2][3]==0)
            indications[2]="GRW_R_READY"
            tap(3306); assert(params.GRW_R_MAP_OPEN==1 and params.GRW_ESM_PRIORITY==1)
            SetCommand(3107,1)
            local field=params.GRW_LEFT_CURSOR
            indications[1]="GRW_HSI_READY GRW_LEFT_TITLE"
            indications[2]="GRW_R_READY GRW_R_PRIORITY GRW_MAP_HEADER"
            advance(2); assert(params.GRW_MAP_CX==0 and params.GRW_ESM_PRIORITY==0)
            SetCommand(3107,0); SetCommand(3107,1); advance(2)
            assert(params.GRW_MAP_CX==180 and params.GRW_LEFT_CURSOR==field)
            indications[1]=selected; indications[2]="GRW_R_READY GRW_MAP_HEADER"
            advance(2); assert(params.GRW_MAP_CX==180 and params.GRW_ESM_PRIORITY==1)
            SetCommand(3107,0); tap(3216); assert(params.GRW_EMIT_OPEN==1)
            tap(3506); assert(params.GRW_R_MAP_OPEN==0 and params.GRW_EMIT_OPEN==1)
            tap(3206); indications[2]=nil; advance(2)
            assert(params.GRW_R_MAP_OPEN==0 and params.GRW_ESM_OPEN==1)
            indications[2]="GRW_R_READY"; tap(3206); tap(3218)
            assert(params.GRW_R_MAP_OPEN==1 and params.GRW_ESM_OPEN==0)
            tap(3418); assert(params.GRW_R_MAP_OPEN==0)
        """)

    def test_hsd_close_pair_and_heartbeat_without_priority(self):
        self.setup_slots()
        self.g.tactical = self.lua.execute((patch.SOURCE.parent / "Growler_TacticalMap.lua").read_bytes())
        self.lua.execute("""
            hsd.rangeIndex=3; hsd.dlinkScope="GLOBAL"; hsd.declutter="MIN"
            mapData={available=true,version=2,trackVersion=1,
                ownship={northM=0,eastM=0,headingDeg=11},
                contacts={{name="a",northM=14.6*1852,eastM=9.5*1852,track={id="T15",quality=4}},
                          {name="b",northM=14.6*1852,eastM=9.5*1852,track={id="T16",quality=3}}}}
            indications[1]="GRW_HSI_READY GRW_LEFT_TITLE"
            indications[2]="GRW_R_READY"
            tap(3206)
            indications[2]="GRW_R_READY GRW_MAP_HEADER GRW_MAP_TEXT_ID1 GRW_MAP_TEXT_TAG1 GRW_MAP_LINE1"
            pollStatus()
            assert(params.GRW_MAP_COUNT==2 and params.GRW_MAP_ID1=="T15" and params.GRW_MAP_ID2=="T16")
            assert(math.abs(params.GRW_MAP_PX1-141)<2 and math.abs(params.GRW_MAP_PY1-216)<2)
            assert(math.abs(params.GRW_MAP_Y1-params.GRW_MAP_Y2)>=36)
            advance(100)
            indications[1]=indications[1].." GRW_HSI_PRIORITY"
            advance(100)
            local logs=table.concat(events,"|")
            assert(logs:find("+tracks+labels+strokes",1,true))
            assert(logs:find("heartbeat field=%d+ priority=false [^|]+selected=1"))
            assert(logs:find("heartbeat field=%d+ priority=true [^|]+selected=1"))
        """)

    def test_hsd_plugin_hidden_panel_cursor_settings_and_stale(self):
        self.setup_slots()
        self.g.tactical = self.lua.execute((patch.SOURCE.parent / "Growler_TacticalMap.lua").read_bytes())
        self.lua.execute("""
            hsd.rangeIndex=4; hsd.dlinkScope="FLIGHT"; hsd.declutter="NORMAL"
            mapData={available=true,version=2,trackVersion=1,
                ownship={northM=0,eastM=0,headingDeg=70},
                contacts={{name="a",displayName="Alpha",northM=0,eastM=12*1852,track={id="T11",quality=4}},
                          {name="b",displayName="Beta",track={id="T12",quality=1,state="FRESH",
                           bearing={northM=0,eastM=0,deg=330}}}}}
            indications[1]="GRW_HSI_READY GRW_LEFT_TITLE"
            indications[2]="GRW_R_READY GRW_R_PRIORITY"
            tap(3206)
            indications[2]=indications[2].." GRW_MAP_HEADER"
            pollStatus()
            assert(params.GRW_MAP_LIVE==1 and params.GRW_MAP_COUNT==2 and hsd.mfdUntil>now)
            assert(params.GRW_MAP_STROKES>0 and params.GRW_MAP_ID2=="BT12")
            tap(3412); frame()
            assert(hsd.focus=="b" and hsd.emitter=="b" and params.GRW_MAP_DETAIL:find("BRG ONLY"))
            SetCommand(3107,0.65); advance(4); SetCommand(3107,0)
            assert(params.GRW_MAP_CX>50)
            tap(3106); frame()
            assert(hsd.focus=="a" and hsd.emitter=="a" and params.GRW_MAP_FLAG1==2)
            tap(3403); frame(); assert(hsd.rangeIndex==3)
            tap(3402); frame(); assert(hsd.rangeIndex==4)
            tap(3409); frame(); assert(params.GRW_MAP_OFFSET==1)
            tap(3408); frame(); assert(hsd.expandName=="a" and params.GRW_MAP_OFFSET==0)
            tap(3408); frame()
            pollStatus()
            tap(3410); frame(); assert(hsd.declutter=="ALL")
            tap(3420); frame(); assert(hsd.dlinkScope=="GLOBAL")
            tap(3419); frame(); assert(hsd.esmGuide)
            tap(3207); assert(params.GRW_EMIT_OPEN==0 and params.GRW_R_MAP_OPEN==1)
            tap(3210); pollStatus()
            assert(params.GRW_EMIT_OPEN==2 and hsd.mfdUntil)
            assert(params.GRW_LEFT_SEL:find("T11  A") and #commands==0)
            indications[2]="GRW_R_READY GRW_MAP_HEADER"
            update(); local x=params.GRW_MAP_CX
            SetCommand(3107,.9); advance(2); SetCommand(3107,0)
            assert(params.GRW_MAP_CX==x)
            mapData.available=false; pollStatus()
            assert(params.GRW_MAP_LIVE==0 and params.GRW_MAP_COUNT==0)
            tap(3418); tap(3218); advance(4); frame()
            assert(not hsd.mfdUntil and params.GRW_ESM_OPEN==0 and #commands==0)
        """)

    def test_confirmed_esm_sync_and_stale_cleanup(self):
        self.setup_bridge()
        self.lua.execute("""
            post_initialize()
            update(); hook.onSimulationFrame(); update()
            assert(params.GRW_EW_STATUS==7 and frames==1)
            assert(params.GRW_ESM_GOAL==5 and params.GRW_ESM_MODE==3)
            indications[1]="GRW_HSI_READY GRW_ESM_ENTRY"
            tap(3201); assert(params.GRW_EMIT_OPEN==4); tap(3207)
            indications[1]="GRW_HSI_READY GRW_LEFT_TITLE GRW_HSI_PRIORITY"
            tap(3320); local duplicate=request
            tap(3217); frame()
            assert(#commands==1 and commands[1]=="esm_task=WIDE")
            assert(params.GRW_ESM_MODE==3 and params.GRW_ESM_FEEDBACK==1)
            request=duplicate; frame()
            assert(#commands==1)
            state.esm.task="WIDE"; lastAccepted=2
            sync()
            assert(params.GRW_ESM_MODE==1 and params.GRW_ESM_FEEDBACK==4)
            tap(3106); frame()
            assert(#commands==2 and commands[2]=="esm_goal=Q3" and params.GRW_ESM_GOAL==5)
            state.esm.goal="Q3"; lastAccepted=3
            sync()
            assert(params.GRW_ESM_GOAL==4)
            state.esm.task="WIDE"; state.esm.goal="Q4"; state.xmit=false
            sync()
            assert(params.GRW_EW_STATUS==2 and params.GRW_ESM_GOAL==5 and #commands==2)
            tap(3220); state.commandContext="new"; frame()
            assert(#commands==2 and params.GRW_ESM_FEEDBACK==2)
            lastReply=now
            tap(3220); frame()
            assert(#commands==3 and commands[3]=="esm_task=BALANCED")
            now=now+5; lastReply=now
            sync()
            assert(#commands==3 and params.GRW_ESM_FEEDBACK==3 and params.GRW_ESM_MODE==1)
            -- Same native inspection identity across formats, reordering and paging.
            local a={name="a",displayName="Big Bird"}
            local b={name="b",displayName="Clam Shell",track={id="T11",quality=4,
                bearing={deg=47},latitude=1,longitude=2,rangeNm=42.6}}
            local c,d={name="c"},{name="d"}
            targets={a,b,c,d}; lastReply=now; sync()
            tap(3216); assert(params.GRW_EMIT_OPEN==1)
            indications[1]="GRW_HSI_READY GRW_HSI_PRIORITY GRW_LEFT_TITLE"
            assert(params.GRW_EMIT_LINE4=="T11 Q4  047  42.6")
            tap(3105); tap(3106)
            targets={b,a,c,d}; frame()
            assert(hsd.emitter=="b" and params.GRW_EMIT_SELECTED==1 and params.GRW_EMIT_ROW==1)
            tap(3102)
            assert(params.GRW_EMIT_OPEN==0 and params.GRW_LEFT_SEL:find("T11  CLAM SHELL"))
            assert(params.GRW_ESM_MODE==1 and params.GRW_ESM_GOAL==5)
            tap(3216); assert(params.GRW_EMIT_OPEN==1)
            tap(3209); tap(3304); frame()
            assert(hsd.emitter=="d" and params.GRW_EMIT_SELECTED==1)
            tap(3216); tap(3216); assert(params.GRW_EMIT_LINE1=="D")
            tap(3207); tap(3203); targets={b,c,d}; frame()
            assert(hsd.emitter=="d" and params.GRW_EMIT_SELECTED==3)
            hsd.emitter="c"; lastReply=now; sync()
            assert(params.GRW_EMIT_SELECTED==2 and #commands==3)
            targets={}; sync()
            assert(params.GRW_EMIT_SELECTED==0 and params.GRW_EMIT_LINE7=="NO CONTACTS")
            tap(3216)
            hsd.jetBusy=true; tap(3220); frame()
            assert(#commands==3)
            now=now+2; sync()
            assert(params.GRW_EW_STATUS==1 and params.GRW_ESM_GOAL==0)
            tap(3209); sync(); assert(#commands==3)
            hook.onSimulationStop(); assert(stopped)
            now=now+2; reply=string.rep("b",64).." 1800000004400 7"; update()
            assert(params.GRW_EW_STATUS==0)
            release()
        """)
        panel = (patch.SOURCE.parent / "Growler_NativePanel.lua").read_bytes()
        self.lua.compile(patch.patch_panel(panel))
        with self.assertRaises(ValueError):
            patch.patch_panel(patch.patch_panel(panel))


LOADER_FIXTURE = b"""
local function addKeyCommands(profileName, layerName, modifiers)
    local keyCommands = InputData.getProfileKeyCommands(profileName)
    for i, command in ipairs(keyCommands) do
        Input.addKeyCombo(command)
    end
end
local function addAxisCommands(profileName, layerName, modifiers)
    local axisCommands = InputData.getProfileAxisCommands(profileName)
    for i, command in ipairs(axisCommands) do
        Input.addAxisCombo(command)
    end
end
return function(layer)
    addKeyCommands("test",layer,mods or {})
    addAxisCommands("test",layer,mods or {})
end
"""


class ResolvedRouterTests(unittest.TestCase):
    def setUp(self):
        self.lua = LuaRuntime()
        self.g = self.lua.globals()
        self.lua.execute("""
            keys = {}; axes = {}; events = {}
            local combos={stick={{key='JOY_BTN11',valid=true,reformers={'mod'}}}}
            for i,n in ipairs({3007,3021,3022,3019,3020,3023}) do
                keys[i]={cockpit_device_id=13,down=n,up=n,value_down=1,value_up=0,combos=combos}
            end
            keys[7]={cockpit_device_id=35,down=3012,up=3012,value_down=1,value_up=0}
            keys[8]={cockpit_device_id=35,down=3005,up=3005}
            keys[1].growler_hsd_rev=12
            keys[9]={cockpit_device_id=14,down=3007,up=3007}
            axes[1]={cockpit_device_id=13,action=3044,combos={throttle={{valid=true,filter={invert=true}}}}}
            axes[2]={cockpit_device_id=13,action=3043}
            axes[3]={cockpit_device_id=35,action=3010}
            for i,id in ipairs({3005,3006,3008,3045}) do
                keys[9+i]={cockpit_device_id=13,down=id,up=id,value_down=1,value_up=0,combos={}}
            end
            axes[1].growler_hsd_rev=12
            log={INFO=1,write=function(_,_,line)table.insert(events,line)end}
            InputData={getProfileKeyCommands=function()return keys end,
                       getProfileAxisCommands=function()return axes end}
            Input={addKeyCombo=function(c)table.insert(k,c)end,
                   addAxisCombo=function(c)table.insert(a,c)end}
        """)
        self.loader = self.lua.execute(patch.patch_loader(LOADER_FIXTURE))

    def load(self, layer="Unit EA-18G"):
        self.lua.execute("k={}; a={}")
        self.loader(layer)

    def test_late_binding_preserves_assignments_filters_and_originals(self):
        self.lua.execute("keys[14]={cockpit_device_id=36,down=3016,up=3016,value_down=1,value_up=0}")
        for _ in range(2):
            self.load()
            self.lua.execute("""
                for i=1,6 do
                    assert(k[i].up==k[i].down)
                    if i==1 then assert(k[i]==keys[i])
                    else assert(k[i].cockpit_device_id==83 and k[i].down==3100+i) end
                    assert(keys[i].cockpit_device_id==13 and k[i].combos==keys[i].combos)
                end
                assert(k[14].down==3406 and k[14].cockpit_device_id==83)
                assert(keys[1].down==3007 and k[7].down==3202 and k[7].cockpit_device_id==83 and k[8]==keys[8] and k[9]==keys[9])
                assert(k[1].combos.stick[1].reformers[1]=='mod')
                assert(a[1].action==3107 and a[2].action==3108 and axes[1].action==3044)
                assert(a[1].combos==axes[1].combos and a[1].combos.throttle[1].filter.invert)
            """)
        trace = self.lua.eval("table.concat(events,'|')")
        self.assertIn("match=SCS-left native=13/3007 valid=1", trace)
        self.assertNotIn("JOY_BTN", trace)

    def test_loader_logs_through_module_without_global_logger(self):
        self.lua.execute("package.loaded.log=log; log=nil")
        self.load()
        trace = self.lua.eval("table.concat(events,'|')")
        self.assertIn("keys native_SCS=true checked=10", trace)
        self.assertIn("axes native_SCS=true checked=2", trace)

    def vpc_layout(self):
        self.lua.execute("""
            vpc = 'LEFT VPC Throttle MT-50CM3 {SIMULATED}'
            InputUtils = {getInputEvent=function(key) return key end}
            InputData.createAxisFilter=function(t) return t end
            InputData.getKeyIsInUseInUiLayer=function(_,key) return key==uiKey end
            for i,id in ipairs({3005,3006,3008,3045}) do
                local button=({20,18,17,16})[i]
                keys[9+i].combos[vpc]={{key='JOY_BTN'..button,valid=true}}
            end
            keys[1].combos={Keyboard={{key=',',valid=true,reformers={'RAlt'}}}}
            keys[6].combos={Keyboard={{key='Enter',valid=true}}}
            axes[1].combos={[vpc]={}}
        """)

    def test_keyboard_only_vpc_layout_gets_native_buttons_and_axes(self):
        self.vpc_layout()
        for _ in range(2):
            self.load()
            self.lua.execute("""
                assert(#keys==13 and #k==15 and #axes==3 and #a==5)
                assert(k[1].combos.Keyboard[1].reformers[1]=='RAlt')
                assert(k[14].down==3007 and k[14].up==3007 and k[14].combos[vpc][1].key=='JOY_BTN19')
                assert(k[15].down==3106 and k[15].up==3106 and k[15].combos[vpc][1].key=='JOY_BTN13')
                assert(a[4].action==3107 and not a[4].combos[vpc][1].filter.invert)
                assert(a[5].action==3108 and a[5].combos[vpc][1].filter.invert)
                for i=8,13 do assert(k[i]==keys[i]) end
                for i=14,15 do
                    assert(k[i].cockpit_device_id==(i==14 and 13 or 83) and k[i].value_down==1 and k[i].value_up==0)
                end
                assert(a[4].cockpit_device_id==83 and a[5].cockpit_device_id==83)
                assert(a[4].combos[vpc][1].filter.deadzone==0.03)
            """)
        trace = self.lua.eval("table.concat(events,'|')")
        self.assertIn("keyboard=1 nonkeyboard=0", trace)
        self.assertNotIn("SIMULATED", trace)

    def test_existing_controls_ui_and_modifiers_win_over_additions(self):
        self.vpc_layout()
        self.lua.execute("""
            keys[1].combos.stick={{key='JOY_BTN11',valid=true}}
            mods={shift={deviceName=vpc,key='JOY_BTN13'}}
            uiKey='JOY_X'
            axes[4]={cockpit_device_id=20,action=3030,combos={[vpc]={{key='JOY_Y',valid=false}}}}
        """)
        self.load()
        self.lua.execute("assert(#k==#keys and #a==#axes and k[1].down==3007 and a[4]==axes[4])")
        trace = self.lua.eval("table.concat(events,'|')")
        for reason in ('existing_controller_binding', 'modifier', 'ui_layer', 'assigned'):
            self.assertIn('reason=' + reason, trace)

    def test_second_filter_failure_leaves_axes_unchanged_and_logs_no_additions(self):
        self.vpc_layout()
        self.lua.execute("""
            function InputData.createAxisFilter(filter)
                if filter.invert then error("incompatible") end
                return filter
            end
        """)
        self.load()
        self.lua.execute("assert(#a==#axes and #k==15 and a[1].action==3107)")
        trace = self.lua.eval("table.concat(events,'|')")
        self.assertIn('stage=filter_JOY_Y', trace)
        self.assertNotIn('axes binding added', trace)

    def test_incomplete_or_ambiguous_hat_never_guesses(self):
        self.vpc_layout()
        self.lua.execute("keys[13].combos[vpc][1].valid=false")
        self.load()
        self.lua.execute("""
            assert(#k==#keys and #a==#axes)
            keys[13].combos[vpc][1].valid=true
            for i=10,13 do
                keys[i].combos['LEFT VPC Throttle MT-50CM3 {SECOND}']=keys[i].combos[vpc]
            end
        """)
        self.load()
        self.lua.execute("assert(#k==#keys and #a==#axes)")

    def test_unavailable_ui_checks_leave_native_routing_intact(self):
        self.vpc_layout()
        self.lua.execute("InputData.getKeyIsInUseInUiLayer=nil")
        self.load()
        self.lua.execute("assert(#k==#keys and #a==#axes and k[1].down==3007 and a[1].action==3107)")
        trace = self.lua.eval("table.concat(events,'|')")
        self.assertIn('compatibility_check_failed stage=check_JOY_BTN19', trace)

    def test_other_layers_and_unmarked_profiles_pass_through(self):
        self.vpc_layout()
        for layer in ("Unit FA-18E","Unit FA-18F","Unit F-16C_50","Unit EA-18G Test","UI"):
            self.load(layer)
            self.lua.execute("assert(#k==#keys and #a==#axes and k[1]==keys[1] and a[1]==axes[1])")
        self.lua.execute("keys[1].growler_hsd_rev=nil; axes[1].growler_hsd_rev=nil")
        self.load()
        self.lua.execute("assert(#k==#keys and #a==#axes and k[1]==keys[1] and a[1]==axes[1])")

    def test_malformed_and_duplicate_rows_fail_open(self):
        self.vpc_layout()
        self.lua.execute("keys[6].up=7; axes[4]=axes[2]")
        self.load()
        self.lua.execute("assert(#k==#keys and #a==#axes and k[1]==keys[1] and a[1]==axes[1])")
        self.lua.execute("keys[6].up=3023; keys[2].combos=1; axes[4]=nil; axes[2].action=1")
        self.load()
        self.lua.execute("assert(#k==#keys and #a==#axes and k[1]==keys[1] and a[1]==axes[1])")

    def test_verified_r6_loader_removal_rejects_modified_helper(self):
        from unittest.mock import patch as override
        current = patch.patch_loader(LOADER_FIXTURE)
        helper = current[current.index(b"-- GrowlerMFD"):current.index(b"local function addKeyCommands(")]
        old_helper = helper.replace(b"input r18.", b"input r6.")
        old_loader = current.replace(helper, old_helper)
        with override.object(patch, "R6_HELPER", hashlib.sha256(old_helper.strip()).hexdigest()):
            self.assertEqual(patch.patch_loader(LOADER_FIXTURE, old_loader=old_loader, legacy=6), old_loader)
            changed = old_loader.replace(b"local function growler", b"local function other")
            with self.assertRaisesRegex(ValueError, "Unrecognized revision 6"):
                patch.patch_loader(LOADER_FIXTURE, old_loader=changed, legacy=6)

    def test_reject_ambiguous_loader(self):
        for data in (b"return {}", LOADER_FIXTURE*2, patch.patch_loader(LOADER_FIXTURE)):
            with self.assertRaises(ValueError):
                patch.patch_loader(data)


class PatchTests(unittest.TestCase):
    @unittest.skipUnless(os.name == "nt", "Windows launcher")
    def test_auto_selects_client_and_blocks_active_dcs(self):
        project = Path(__file__).resolve().parents[1]
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            scripts = base / "scripts"
            scripts.mkdir()
            for name in ("autoinstall.bat", "autoinstall-mfd.bat", "uninstall-mfd.bat",
                         "scripts/autoinstall-mfd.ps1", "scripts/growler-task.ps1"):
                shutil.copyfile(project / name, base / name)
            with (scripts / "growler-task.ps1").open("a") as helper:
                helper.write("""
function Get-ItemProperty {}
function Get-GrowlerSavedGames { $env:TEST_SAVED }
function Get-Process { if ($env:TEST_BUSY) { 'DCS' } }
""")
            (scripts / "mfd_test.py").write_text(
                "import sys, os\nmode=os.environ['TEST_MODE']\n"
                "extra=['--dcs-root',os.environ['TEST_DCS']] if mode=='install' else []\n"
                "assert sys.argv[1:] == [mode, os.environ['TEST_PLAYER']]+extra\n")
            client = base / "DCS World"
            # Installation is outside the simulated Saved Games profile.
            (client / "bin").mkdir(parents=True)
            (client / "bin/DCS.exe").touch()
            (client / patch.LOADER).parent.mkdir(parents=True)
            (client / patch.LOADER).write_bytes(LOADER_FIXTURE)
            for profile in ("DCS.server", "DCS.client"):
                player = base / profile / "Mods/aircraft/CJS Player"
                (player / "Input/EA-18G").mkdir(parents=True)
                (player / "Cockpit/Scripts").mkdir(parents=True)
                (player / "Cockpit/Scripts/device_init.lua").touch()
                (player / "entry.lua").touch()
                (base / profile / "Logs").mkdir()
                (base / profile / "Logs/dcs.log").write_text(f'Command line: "{client}/bin/DCS.exe"')
            for mode, name, busy in (("install", "autoinstall", "1"), ("install", "autoinstall", ""),
                                     ("remove", "uninstall", "")):
                env = dict(os.environ, TEST_SAVED=tmp, TEST_DCS=str(client), TEST_BUSY=busy, TEST_MODE=mode, TEST_PLAYER=str(player))
                run = subprocess.run([str(base / (name + "-mfd.bat"))], env=env, input=b"\n",
                                     capture_output=True, timeout=20)
                transcript = (base / "build" / f"mfd-{mode}.log").read_text(encoding="utf-8-sig")
                self.assertIn("Automatic discovery found 1", transcript)
                if busy:
                    self.assertNotEqual(run.returncode, 0)
                    self.assertIn(b"Close DCS", run.stderr)
                    self.assertIn("Setup stopped: Close DCS", transcript)
                else:
                    self.assertEqual(run.returncode, 0, run.stderr)
                    self.assertNotIn("Setup stopped", transcript)

    def test_round_trip(self):
        from unittest.mock import patch as override
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            client = root / "client"
            loader = client / patch.LOADER
            loader.parent.mkdir(parents=True)
            loader.write_bytes(LOADER_FIXTURE)
            (client / "bin").mkdir()
            (client / "bin/DCS.exe").touch()
            data = {n: b'-- fixture\nreturn res\n' if n.startswith('Input/') else b'-- fixture\n'
                    for n in patch.HASHES}
            for n in (*patch.RADAR, *patch.HSI_FILES):
                data[n] = b'dofile("defs")\n-- radar\n'
            data[patch.CHECK] = b"-- original checklist\n"
            data[patch.DYNAMIC] = b'dofile("defs")\n-- dynamic\n'
            data[patch.CLICK] = b"fixture"
            data[patch.SA] = b'dofile("defs")\nlocal TDC_Root = "TDC_Root"\n'
            data[patch.MENU] = b'add_PB_label(1, {"A", nil})\naddMenuLabel("TAC", rootName, nil, true)\n'
            for name, raw in data.items():
                (root / name).parent.mkdir(parents=True, exist_ok=True)
                (root / name).write_bytes(raw)
            with self.assertRaises(ValueError):
                patch.apply(root, 'install')
            for n in patch.ROUTE_DEFS:
                (root / n).write_bytes(b"fixture")
            defs = override.dict(patch.ROUTE_DEFS, {n: hashlib.sha256(b"fixture").hexdigest()
                                                    for n in patch.ROUTE_DEFS})
            defs.start()
            self.addCleanup(defs.stop)
            digests = {k: hashlib.sha256(v).hexdigest() for k,v in data.items()}
            del digests[patch.CHECK]
            del digests[patch.CLICK]
            with (override.object(patch, 'SA_HASH', digests.pop(patch.SA)),
                  override.object(patch, 'DYNAMIC_HASH', digests.pop(patch.DYNAMIC)),
                  override.dict(patch.HSI_FILES, {n:digests.pop(n) for n in patch.HSI_FILES}),
                  override.dict(patch.RADAR, {n:digests.pop(n) for n in patch.RADAR}),
                  override.dict(patch.HASHES, digests)):
                replace = patch.replace
                events = []

                def fail_second_write(path, raw):
                    if path == root / patch.INIT:
                        raise OSError("test write failure")
                    replace(path, raw)

                with override.object(patch, 'replace', fail_second_write), self.assertRaises(OSError):
                    patch.apply(root, 'install', events.append, client)
                self.assertIn(f"rollback restored {patch.DEVICES}", events)
                self.assertEqual((root / patch.DEVICES).read_bytes(), data[patch.DEVICES])
                self.assertFalse((root / ".growler-mfd-test-backup").exists())

                def fail_loader_write(path, raw):
                    if path == loader:
                        raise PermissionError("test loader write failure")
                    replace(path, raw)

                with override.object(patch, "replace", fail_loader_write), self.assertRaises(PermissionError):
                    patch.apply(root, "install", dcs_root=client)
                self.assertFalse((root / patch.DEVICE).exists())
                self.assertEqual(loader.read_bytes(), LOADER_FIXTURE)
                (client / "bin/DCS_server.exe").touch()
                with self.assertRaises(ValueError):
                    patch.apply(root, "install", dcs_root=client)
                (client / "bin/DCS_server.exe").unlink()
                patch.apply(root, "check", dcs_root=client)
                patch.apply(root, "install", dcs_root=client)
                self.assertEqual(loader.read_bytes(), patch.patch_loader(LOADER_FIXTURE))
                loader.write_bytes(LOADER_FIXTURE)
                with self.assertRaisesRegex(ValueError, "Incomplete installation"):
                    patch.apply(root, "check")
                with override.object(patch, "replace", fail_loader_write), self.assertRaises(PermissionError):
                    patch.apply(root, "install")
                self.assertEqual(loader.read_bytes(), LOADER_FIXTURE)
                patch.apply(root, "install")
                self.assertEqual(loader.read_bytes(), patch.patch_loader(LOADER_FIXTURE))
                device = root / patch.DEVICE
                installed = device.read_bytes()
                for kind in ("joystick", "keyboard"):
                    lua = LuaRuntime()
                    lua.execute(PROFILE)
                    lua.execute("""
                        res={keyCommands={{cockpit_device_id=13,down=3007},{cockpit_device_id=35,down=3007}},
                             axisCommands={{cockpit_device_id=13,action=3044}}}
                    """)
                    profile = lua.execute((root / f"Input/EA-18G/{kind}/default.lua").read_bytes())
                    self.assertEqual(len(profile.keyCommands), 2)
                    self.assertEqual(len(profile.axisCommands), 1)
                    self.assertEqual(profile.keyCommands[1].growler_hsd_rev, 12)
                    self.assertEqual(profile.keyCommands[1].down, 3007)
                    self.assertIsNone(profile.keyCommands[2].growler_hsd_rev)
                    self.assertEqual(profile.axisCommands[1].growler_hsd_rev, 12)
                    self.assertEqual(profile.axisCommands[1].action, 3044)
                for name in (patch.MENU, patch.CHECK, patch.SA, patch.DYNAMIC):
                    self.assertEqual((root / name).read_bytes(), data[name])
                page = root / patch.HSI
                content = page.read_bytes()
                self.assertIn(b'GRW_STOCK_HSI_MAIN', content)
                self.assertIn(b'GRW_STOCK_HSI_BACKUP_COMMON', (root / patch.HSI_COMMON).read_bytes())
                self.assertIn(b'GROWLER_MFD_TEST', (root / patch.CLICK).read_bytes())
                self.assertIn(b"GRW_HSI_ROOT", content)
                LuaRuntime().compile(content)
                page.write_bytes(content + b"-- local edit")
                with self.assertRaisesRegex(ValueError, "Changed since install"):
                    patch.apply(root, 'remove')
                page.write_bytes(content)
                patch.apply(root, 'install')
                patch.apply(root, 'check')
                self.assertEqual(device.read_bytes(), installed)
                device.write_bytes(b'changed')
                with self.assertRaises(ValueError):
                    patch.apply(root, 'install')
                with self.assertRaises(ValueError):
                    patch.apply(root, 'remove')
                device.write_bytes(installed)
                loader.write_bytes(patch.patch_loader(LOADER_FIXTURE) + b'-- changed')
                with self.assertRaises(ValueError):
                    patch.apply(root, 'remove')
                loader.write_bytes(patch.patch_loader(LOADER_FIXTURE))
                patch.apply(root, 'remove')
                self.assertEqual(loader.read_bytes(), LOADER_FIXTURE)
                patch.apply(root, 'install', dcs_root=client)
                loader.write_bytes(b'-- DCS repair')
                patch.apply(root, 'remove')
                self.assertEqual(loader.read_bytes(), b'-- DCS repair')
                self.assertFalse(device.exists())
                for name, raw in data.items():
                    self.assertEqual((root / name).read_bytes(), raw)
