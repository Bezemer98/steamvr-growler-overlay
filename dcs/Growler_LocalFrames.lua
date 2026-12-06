-- Bounded, authenticated reassembly for the private loopback transport.
-- Does not dispatch commands or change the DCS multiplayer wire protocol.
local frames={}
function frames.new()
  local self={}
  function self:reset() self.pending=nil end
  function self:accept(frame,session,token,lastAccepted,lastSent,now)
    local p=self.pending
    if p and now-p.at>1 then self.pending=nil; p=nil end
    if type(frame)~='table' or frame.v~=1 or frame.kind~='local_frame' or frame.session~=session or
        frame.ew_token~=token or type(frame.id)~='number' or frame.id%1~=0 or frame.id<=lastAccepted or frame.id>lastSent or
        type(frame.part)~='number' or frame.part%1~=0 or type(frame.total)~='number' or frame.total%1~=0 or
        frame.total<2 or frame.total>20 or frame.part<1 or frame.part>frame.total or
        type(frame.body)~='string' or #frame.body<1 or #frame.body>3000 then return nil end
    if p and frame.id<p.id then return nil end
    if not p or frame.id>p.id then
      p={id=frame.id,total=frame.total,at=now,parts={},bytes=0,count=0}; self.pending=p
    end
    if frame.total~=p.total then self:reset(); return nil end
    if p.parts[frame.part] then
      if p.parts[frame.part]~=frame.body then self:reset() end
      return nil
    end
    p.parts[frame.part]=frame.body; p.count=p.count+1; p.bytes=p.bytes+#frame.body
    if p.bytes>60000 then self:reset(); return nil end
    if p.count==p.total then
      local body=table.concat(p.parts); self:reset(); return body
    end
  end
  return self
end
return frames
