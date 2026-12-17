-- Scoped inside the existing native hook. Read only the accepted panel state.
do
    local server, secret, nextPoll, attempted = nil, nil, 0, false
    local stage, replied = "init", false
    local modes = {WIDE=2, BALANCED=4, FOCUS=6}
    local function shutdown()
        if server then pcall(server.close,server) end
        server, secret, nextPoll = nil, nil, 0
    end
    local function start()
        attempted=true
        stage="config"
        local port, token = 0, "GRW_EW_CONFIG"
        secret=token
        assert(#secret==64 and port>=49152 and port<=65535)
        stage="udp"
        server=assert(socket.udp())
        assert(server:settimeout(0))
        stage="bind"
        assert(server:setsockname("127.0.0.1",port))
        stage="receive"
        log.write("GrowlerMFD",log.INFO,"EW panel r11 read-only ready")
    end
    local function respond()
        if not running then return end
        local now=socket.gettime()
        if now<nextPoll then return end
        nextPoll=now+0.1
        if not attempted then start() end
        if not server then return end
        for _=1,4 do
            local raw,ip,port=server:receivefrom(100)
            if not raw then break end
            local token,id=raw:match("^([a-f0-9]+) (%d+)$")
            if ip=="127.0.0.1" and token==secret and #id==13 and math.abs(now-tonumber(id)/1000)<1 then
                local mode=type(state.esm)=="table" and modes[state.esm.task]
                local code=1
                if ready and not paused and now-lastReply<1.5 and now>=lastReply
                   and mode and type(state.xmit)=="boolean" then
                    code=mode+(state.xmit and 1 or 0)
                end
                stage="reply"
                local sent=server:sendto(raw.." "..code,ip,port)
                if not replied then
                    log.write("GrowlerMFD",log.INFO,"EW panel first valid poll reply="..tostring(sent~=nil))
                    replied=true
                end
                stage="receive"
            end
        end
    end
    local frame,stop=hook.onSimulationFrame,hook.onSimulationStop
    function hook.onSimulationFrame(...)
        frame(...)
        if not pcall(respond) then
            shutdown()
            log.write("GrowlerMFD",log.INFO,"EW panel r11 link unavailable stage="..stage)
        end
    end
    function hook.onSimulationStop(...)
        shutdown()
        attempted, replied=false, false
        return stop(...)
    end
end
