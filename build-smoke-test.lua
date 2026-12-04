local out = 'D:/Aseprite MCP/build-aseprite/smoke-test/'
local sprite = Sprite(16, 16, ColorMode.RGB)
local color = app.pixelColor.rgba(220, 40, 90, 255)
sprite.cels[1].image:drawPixel(3, 4, color)
sprite:saveAs(out .. 'test.aseprite')
sprite:saveAs(out .. 'test.png')
sprite:close()
for _, name in ipairs({'test.aseprite', 'test.png'}) do
  local loaded = app.open(out .. name)
  assert(loaded and loaded.width == 16 and loaded.height == 16, name)
  assert(loaded.cels[1].image:getPixel(3, 4) == color, name .. ': pixel mismatch')
  loaded:close()
end
print('PASS: create, save and reopen ASEPRITE/PNG; pixel preserved')
