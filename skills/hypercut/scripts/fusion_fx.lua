-- Native Resolve (Fusion) hypercut effects, built per timeline clip so the user can tweak every node.
-- Proven live 2026-12-16 (Resolve 21.0.4 Free, resolve-pilot bridge): leak + flash on the drop of "anini_v3_hypercut".
--
-- How to call through resolve-pilot run_lua: `args` only exists for library snippets, so PREPEND a params table,
-- then this file's body, then one of the calls at the bottom, e.g.
--   local P = {clip = 5, clip_start = 77, clip_len = 11, ev_start = 77, n = 3, a = {1.0, 0.6, 0.25}}  -- then: return HC.flash(P)
-- Frame maths: a clip's Fusion comp renders frames 0..dur-1 = timeline frames clip_start..clip_start+dur-1
-- (COMPN_GlobalStart is negative: that's the handle, ignore it). An event that crosses a cut needs a call on EACH clip
-- with the same ev_start/n; every comp computes its own slice of the animation.
-- After building, call HC.refresh(clip) in a SEPARATE run_lua call, or timeline_frames shows stale frames.

HC = HC or {}

local function comp_of(clip)
  local it = rp.timeline():GetItemListInTrack("video", 1)[clip]
  return it, (it:GetFusionCompCount() > 0 and it:GetFusionCompByIndex(1) or it:AddFusionComp())
end

-- insert `merge` between whatever feeds MediaOut and MediaOut (effects stack in call order)
local function insert_before_out(comp, merge)
  local mo = comp:FindTool("MediaOut1"); local prev = mo.Input:GetConnectedOutput():GetTool()
  merge:ConnectInput("Background", prev); mo:ConnectInput("Input", merge)
end

local function keyed_blend(comp, tool, P, envfn)
  tool:AddModifier("Blend", "BezierSpline")
  for f = 0, P.clip_len - 1 do
    local k = P.clip_start + f - P.ev_start
    tool.Blend[f] = (k >= 0 and k < P.n) and envfn(k) or 0
  end
end

-- White flash: Background white -> Merge (Screen), blend keyed per event frame from P.a (e.g. {1.0, 0.6, 0.25}).
function HC.flash(P)
  local it, comp = comp_of(P.clip); comp:Lock()
  local tag = P.name or ("Flash" .. P.ev_start)
  local bg = comp:AddTool("Background", 1, 3); bg:SetAttrs({TOOLS_Name = tag .. "White"})
  bg.UseFrameFormatSettings = 0; bg.Width = P.w or 1080; bg.Height = P.h or 1920
  bg.TopLeftRed = 1; bg.TopLeftGreen = 1; bg.TopLeftBlue = 1; bg.TopLeftAlpha = 1
  local m = comp:AddTool("Merge", 2, 3); m:SetAttrs({TOOLS_Name = tag .. "Merge"})
  insert_before_out(comp, m); m:ConnectInput("Foreground", bg); m.ApplyMode = "Screen"
  keyed_blend(comp, m, P, function(k) return P.a[k + 1] or 0 end)
  comp:Unlock(); return {clip = P.clip, tool = m.Name}
end

-- Light leak: FastNoise (black -> P.col) masked by a soft Ellipse drifting along P.path (image coords, y down),
-- Merge (Screen), blend = sin(pi*p)^1.5 swell over the event. P.gain scales it (1 = preview strength; native read softer, try 1.4).
function HC.leak(P)
  local it, comp = comp_of(P.clip); comp:Lock()
  local tag = P.name or ("Leak" .. P.ev_start)
  local fn = comp:AddTool("FastNoise", 1, 4); fn:SetAttrs({TOOLS_Name = tag .. "Noise"})
  fn.UseFrameFormatSettings = 0; fn.Width = P.w or 1080; fn.Height = P.h or 1920
  fn.Detail = 1.5; fn.Contrast = 1.3; fn.Brightness = 0.1; fn.XScale = 1.2; fn.SeetheRate = 0.3
  fn.Color1Red = 0; fn.Color1Green = 0; fn.Color1Blue = 0; fn.Color1Alpha = 1
  fn.Color2Red = P.col[1]; fn.Color2Green = P.col[2]; fn.Color2Blue = P.col[3]; fn.Color2Alpha = 1
  local el = comp:AddTool("EllipseMask", 1, 5); el:SetAttrs({TOOLS_Name = tag .. "Shape"})
  el.Width = 1.1; el.Height = 0.9; el.SoftEdge = 0.35; fn:ConnectInput("EffectMask", el)
  el:AddModifier("Center", "XYPath"); local path = el.Center:GetConnectedOutput():GetTool()
  path:AddModifier("X", "BezierSpline"); path:AddModifier("Y", "BezierSpline")
  local m = comp:AddTool("Merge", 2, 4); m:SetAttrs({TOOLS_Name = tag .. "Merge"})
  insert_before_out(comp, m); m:ConnectInput("Foreground", fn); m.ApplyMode = "Screen"
  for f = 0, P.clip_len - 1 do
    local k = P.clip_start + f - P.ev_start
    if k >= 0 and k < P.n then
      local p = k / (P.n - 1)
      path.X[f] = P.path[1] + (P.path[3] - P.path[1]) * p; path.Y[f] = 1 - (P.path[2] + (P.path[4] - P.path[2]) * p)
    end
  end
  keyed_blend(comp, m, P, function(k) return math.min(1, (P.gain or 1) * math.sin(math.pi * k / (P.n - 1)) ^ 1.5) end)
  comp:Unlock(); return {clip = P.clip, tool = m.Name}
end

-- Refresh (separate call!): nudge one input on every tool and toggle the clip, so renders/grabs pick up the edit.
function HC.refresh(clip)
  local it = rp.timeline():GetItemListInTrack("video", 1)[clip]
  if it:GetFusionCompCount() > 0 then
    local comp = it:GetFusionCompByIndex(1)
    for _, t in pairs(comp:GetToolList(false)) do
      local id = t:GetAttrs().TOOLS_RegID
      if id == "Merge" then local v = t:GetInput("Angle") or 0; t:SetInput("Angle", v + 0.001); t:SetInput("Angle", v) end
    end
  end
  it:SetClipEnabled(false); it:SetClipEnabled(true); return true
end

-- Other effects (glitch, grain, ...) are built on request the same way; see references/resolve-handoff.md tool map.
