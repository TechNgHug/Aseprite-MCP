-- Shared helper utilities for Aseprite MCP Lua templates

local function write_result(payload)
  local encoded = json.encode(payload)
  if PARAMS and PARAMS.result_json_path then
    local f, err = io.open(PARAMS.result_json_path, "w")
    if f then
      f:write(encoded)
      f:close()
    else
      io.stderr:write("Failed to write result JSON file: " .. tostring(err) .. "\n")
    end
  end
  print("__ASEPRITE_MCP_JSON__:" .. encoded)
end

local function fail_with(msg)
  write_result({ ok = false, error = tostring(msg) })
  error(tostring(msg))
end

local function parse_color_mode(mode_str)
  if mode_str == "rgba" then
    return ColorMode.RGB
  elseif mode_str == "indexed" then
    return ColorMode.INDEXED
  elseif mode_str == "grayscale" then
    return ColorMode.GRAYSCALE
  else
    fail_with("Unsupported color_mode: " .. tostring(mode_str))
  end
end

local function color_mode_name(mode)
  if mode == ColorMode.RGB then
    return "rgba"
  elseif mode == ColorMode.INDEXED then
    return "indexed"
  elseif mode == ColorMode.GRAYSCALE then
    return "grayscale"
  else
    return "unknown"
  end
end

local function hex_to_color(hex_str)
  local clean = tostring(hex_str):gsub("^#", "")
  if #clean == 3 or #clean == 4 then
    local expanded = ""
    for i = 1, #clean do
      local ch = clean:sub(i, i)
      expanded = expanded .. ch .. ch
    end
    clean = expanded
  end
  if #clean == 6 then
    clean = clean .. "FF"
  end
  if #clean ~= 8 then
    fail_with("Invalid hex color: " .. tostring(hex_str))
  end
  local r = tonumber(clean:sub(1, 2), 16)
  local g = tonumber(clean:sub(3, 4), 16)
  local b = tonumber(clean:sub(5, 6), 16)
  local a = tonumber(clean:sub(7, 8), 16)
  if not r or not g or not b or not a then
    fail_with("Invalid hex digits in color: " .. tostring(hex_str))
  end
  return Color { r = r, g = g, b = b, a = a }
end

local function color_to_hex(c)
  return string.format("#%02X%02X%02X%02X", c.red, c.green, c.blue, c.alpha)
end

local function open_sprite(file_path)
  if not app.fs.isFile(file_path) then
    fail_with("Sprite file not found: " .. tostring(file_path))
  end
  local sprite = app.open(file_path)
  if not sprite then
    fail_with("Failed to open sprite file: " .. tostring(file_path))
  end
  app.activeSprite = sprite
  return sprite
end

local function find_layer_by_name(layers, target_name)
  for _, layer in ipairs(layers) do
    if layer.name == target_name then
      return layer
    end
    if layer.isGroup and layer.layers then
      local found = find_layer_by_name(layer.layers, target_name)
      if found then
        return found
      end
    end
  end
  return nil
end

local function ensure_frame(sprite, frame_number)
  while #sprite.frames < frame_number do
    sprite:newEmptyFrame()
  end
  return sprite.frames[frame_number]
end

local function ensure_layer(sprite, layer_name)
  local layer = find_layer_by_name(sprite.layers, layer_name)
  if not layer then
    layer = sprite:newLayer()
    layer.name = layer_name
  end
  if layer.isGroup then
    fail_with("Layer '" .. tostring(layer_name) .. "' is a group layer and cannot hold pixels.")
  end
  return layer
end

local function ensure_canvas_cel(sprite, layer, frame_number)
  ensure_frame(sprite, frame_number)
  local cel = layer:cel(frame_number)
  if not cel then
    cel = sprite:newCel(layer, frame_number)
  else
    -- Normalize cel image to full canvas bounds at (0, 0) so sprite coordinates match image coordinates
    local img = cel.image
    local pos = cel.position
    if pos.x ~= 0 or pos.y ~= 0 or img.width ~= sprite.width or img.height ~= sprite.height then
      local canvas_img = Image(sprite.spec)
      canvas_img:drawImage(img, pos)
      cel.image = canvas_img
      cel.position = Point(0, 0)
    end
  end
  return cel
end

local function collect_layers_metadata(layers, out_list)
  for _, layer in ipairs(layers) do
    local cel_frames = {}
    if layer.cels then
      for _, cel in ipairs(layer.cels) do
        table.insert(cel_frames, cel.frameNumber)
      end
    end
    table.insert(out_list, {
      name = layer.name,
      is_visible = layer.isVisible,
      is_editable = layer.isEditable,
      is_group = layer.isGroup,
      is_background = layer.isBackground,
      opacity = layer.opacity,
      cel_frames = cel_frames
    })
    if layer.isGroup and layer.layers then
      collect_layers_metadata(layer.layers, out_list)
    end
  end
end

local function collect_palette_hex(sprite)
  local pal = sprite.palettes[1]
  local colors = {}
  if pal then
    for i = 0, #pal - 1 do
      table.insert(colors, color_to_hex(pal:getColor(i)))
    end
  end
  return colors
end

local function parse_ani_dir(dir_str)
  if dir_str == "forward" then
    return AniDir.FORWARD
  elseif dir_str == "reverse" then
    return AniDir.REVERSE
  elseif dir_str == "pingpong" then
    return AniDir.PING_PONG
  else
    fail_with("Unsupported ani_dir: " .. tostring(dir_str))
  end
end

local function ani_dir_name(dir_val)
  if dir_val == AniDir.FORWARD then
    return "forward"
  elseif dir_val == AniDir.REVERSE then
    return "reverse"
  elseif dir_val == AniDir.PING_PONG or dir_val == AniDir.PING_PONG_REVERSE then
    return "pingpong"
  else
    return "forward"
  end
end

local function collect_frame_durations(sprite)
  local durations = {}
  for _, frame in ipairs(sprite.frames) do
    table.insert(durations, {
      frame_number = frame.frameNumber,
      duration_ms = math.floor(frame.duration * 1000 + 0.5)
    })
  end
  return durations
end

local function collect_tags_metadata(sprite)
  local tags = {}
  for _, tag in ipairs(sprite.tags) do
    table.insert(tags, {
      name = tag.name,
      from_frame = tag.fromFrame.frameNumber,
      to_frame = tag.toFrame.frameNumber,
      ani_dir = ani_dir_name(tag.aniDir)
    })
  end
  return tags
end

local function collect_image_layers(layers, out_list)
  for _, layer in ipairs(layers) do
    if layer.isGroup and layer.layers then
      collect_image_layers(layer.layers, out_list)
    elseif layer.isImage then
      table.insert(out_list, layer)
    end
  end
end

local function snapshot_frame_cels(sprite, frame_number)
  local image_layers = {}
  collect_image_layers(sprite.layers, image_layers)
  local snapshots = {}
  for _, layer in ipairs(image_layers) do
    local cel = layer:cel(frame_number)
    if cel then
      table.insert(snapshots, {
        layer = layer,
        image = cel.image:clone(),
        position = Point(cel.position.x, cel.position.y),
        opacity = cel.opacity,
        zIndex = cel.zIndex
      })
    end
  end
  return snapshots
end

local function restore_frame_cels(sprite, target_frame, snapshots, skip_layer)
  for _, item in ipairs(snapshots) do
    if not skip_layer or item.layer ~= skip_layer then
      local new_cel = sprite:newCel(item.layer, target_frame, item.image:clone(), item.position)
      if new_cel then
        new_cel.opacity = item.opacity
        new_cel.zIndex = item.zIndex
      end
    end
  end
end

local function pixel_to_rgba(sprite, img, px)
  if sprite.colorMode == ColorMode.RGB then
    return app.pixelColor.rgbaR(px),
      app.pixelColor.rgbaG(px),
      app.pixelColor.rgbaB(px),
      app.pixelColor.rgbaA(px)
  elseif sprite.colorMode == ColorMode.GRAYSCALE then
    local v = app.pixelColor.grayaV(px)
    local a = app.pixelColor.grayaA(px)
    return v, v, v, a
  else
    if px == sprite.transparentColor then
      return 0, 0, 0, 0
    end
    local pal = sprite.palettes[1]
    if pal and px >= 0 and px < #pal then
      local c = pal:getColor(px)
      return c.red, c.green, c.blue, c.alpha
    end
    return 0, 0, 0, 0
  end
end

local function restack_layer_below(target_layer, ref_layer)
  if target_layer == ref_layer then
    return
  end
  if target_layer.parent ~= ref_layer.parent then
    target_layer.parent = ref_layer.parent
  end
  if target_layer.stackIndex > ref_layer.stackIndex then
    target_layer.stackIndex = ref_layer.stackIndex
  end
end

local function run_safely(fn)
  local ok, err = pcall(fn)
  if not ok then
    fail_with(err)
  end
end
