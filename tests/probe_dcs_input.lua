-- Read-only diagnostics: never disable any device or change any configuration.
local ok, input = pcall(require, 'Input')
local function report(message) log.write('GrowlerInputProbe', log.INFO, message) end
report('require Input=' .. tostring(ok))
if ok then
  for _, name in ipairs({'getDevices', 'getDeviceTypeName', 'getMouseDeviceTypeName', 'setDeviceDisabled'}) do
    report(name .. '=' .. type(input[name]))
  end
  local success, devices = pcall(input.getDevices)
  report('getDevices success=' .. tostring(success) .. ' result=' .. type(devices))
  if success and type(devices) == 'table' then
    for key, name in pairs(devices) do
      local typed, kind = pcall(input.getDeviceTypeName, name)
      report('device key=' .. tostring(key) .. ' value=' .. tostring(name) .. ' type=' .. tostring(typed and kind))
    end
  end
end
report('Input.Data loaded=' .. tostring(package.loaded['Input.Data'] ~= nil))
