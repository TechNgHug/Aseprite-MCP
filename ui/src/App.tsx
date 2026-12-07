import { useEffect, useMemo, useRef, useState } from 'react';
import type { CallToolResult } from '@modelcontextprotocol/sdk/types.js';
import {
  App,
  applyDocumentTheme,
  applyHostStyleVariables,
} from '@modelcontextprotocol/ext-apps';

interface LayerInfo {
  name: string;
  is_visible: boolean;
  is_editable: boolean;
  is_group: boolean;
  is_background: boolean;
  opacity: number;
  cel_frames: number[];
}

interface FrameInfo {
  frame_number: number;
  duration_ms: number;
}

interface SpritePreviewData {
  file_path?: string;
  output_path?: string;
  width?: number;
  height?: number;
  color_mode?: string;
  frames_count?: number;
  frame_number?: number;
  frames?: FrameInfo[];
  layers?: LayerInfo[];
  palette?: string[];
  preview_data_url?: string;
  tool_name?: string;
  message?: string;
  error?: string;
}

export type StudioTool = (name: string, args: Record<string, unknown>) => Promise<CallToolResult>;

export default function AppView({ localTool, opened }: { localTool?: StudioTool; opened?: CallToolResult }) {
  const appRef = useRef<App | null>(null);
  const [connected, setConnected] = useState(false);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [data, setData] = useState<SpritePreviewData | null>(null);

  const [pathInput, setPathInput] = useState('');
  const [zoom, setZoom] = useState<number>(8);
  const [showGrid, setShowGrid] = useState<boolean>(true);
  const [activeFrame, setActiveFrame] = useState<number>(1);
  const [selectedLayer, setSelectedLayer] = useState<string>('');
  const [selectedColor, setSelectedColor] = useState<string>('#FF4D6DFF');
  const [paintMode, setPaintMode] = useState<boolean>(false);
  const [hoverPixel, setHoverPixel] = useState<{ x: number; y: number } | null>(null);
  const [playing, setPlaying] = useState<boolean>(false);
  const [canMessage, setCanMessage] = useState<boolean>(false);

  const currentFilePath = data?.file_path || data?.output_path || '';

  useEffect(() => {
    const sprite = opened?.structuredContent as SpritePreviewData | undefined;
    if (!sprite) return;
    setPlaying(false);
    setData(sprite);
    setPathInput(sprite.file_path || sprite.output_path || '');
    setActiveFrame(sprite.frame_number ?? 1);
    setSelectedLayer(sprite.layers?.find((layer) => layer.is_editable && !layer.is_group)?.name ?? '');
    setError(null);
  }, [opened]);

  useEffect(() => {
    if (localTool) {
      setConnected(true);
      return;
    }
    const app = new App({ name: 'Aseprite Studio', version: '1.0.0' }, {});
    appRef.current = app;

    app.ontoolinput = ({ arguments: args }) => {
      setLoading(true);
      setError(null);
      const argPath = (args as Record<string, unknown> | undefined)?.file_path ||
        (args as Record<string, unknown> | undefined)?.output_path;
      if (typeof argPath === 'string' && argPath.length > 0) {
        setPathInput(argPath);
      }
    };

    app.ontoolresult = (result) => {
      setLoading(false);
      const sc = result.structuredContent as SpritePreviewData | undefined;
      if (result.isError) {
        setError(sc?.error || 'Tool reported an error.');
      } else {
        setError(null);
      }
      if (sc) {
        setData(sc);
        const fp = sc.file_path || sc.output_path;
        if (fp) setPathInput(fp);
        if (sc.frame_number) setActiveFrame(sc.frame_number);
        if (sc.layers && sc.layers.length > 0) {
          const firstEditable = sc.layers.find((l) => !l.is_group) ?? sc.layers[0];
          setSelectedLayer((prev) => prev || firstEditable.name);
        }
        if (sc.palette && sc.palette.length > 0) {
          setSelectedColor((prev) => prev || sc.palette![0]);
        }
      }
    };

    app.ontoolcancelled = () => {
      setLoading(false);
    };

    app.onhostcontextchanged = (ctx) => {
      if (ctx.theme) applyDocumentTheme(ctx.theme);
      if (ctx.styles?.variables) applyHostStyleVariables(ctx.styles.variables);
    };

    app.connect().then(() => {
      setConnected(true);
      const ctx = app.getHostContext();
      if (ctx?.theme) applyDocumentTheme(ctx.theme);
      if (ctx?.styles?.variables) applyHostStyleVariables(ctx.styles.variables);
      const caps = app.getHostCapabilities();
      setCanMessage(Boolean(caps?.message));
    }).catch((err: unknown) => {
      setError(err instanceof Error ? err.message : String(err));
    });

    return () => {
      appRef.current = null;
    };
  }, [localTool]);

  const callTool: StudioTool = (name, args) => {
    if (localTool) return localTool(name, args);
    if (!appRef.current) return Promise.reject(new Error('MCP connection is unavailable.'));
    return appRef.current.callServerTool({ name, arguments: args });
  };

  const refreshPreview = async (targetPath: string, frameNumber: number) => {
    if (!connected || !targetPath.trim() || loading) return;
    setLoading(true);
    setError(null);
    try {
      const res = await callTool('app_inspect_sprite', { file_path: targetPath.trim(), frame_number: frameNumber });
      const sc = res.structuredContent as SpritePreviewData | undefined;
      if (res.isError) {
        setError(sc?.error || 'Failed to load sprite preview.');
      } else if (sc) {
        setData(sc);
        if (sc.frame_number) setActiveFrame(sc.frame_number);
        if (!sc.layers?.some((layer) => layer.name === selectedLayer && layer.is_editable && !layer.is_group)) {
          setSelectedLayer(sc.layers?.find((layer) => layer.is_editable && !layer.is_group)?.name ?? '');
        }
      }
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    if (!playing || loading || !data?.frames_count || data.frames_count <= 1 || !currentFilePath) {
      return;
    }
    const frameObj = data.frames?.find((f) => f.frame_number === activeFrame);
    const delay = Math.max(80, frameObj?.duration_ms ?? 150);
    const timer = window.setTimeout(() => {
      const next = activeFrame >= (data.frames_count ?? 1) ? 1 : activeFrame + 1;
      void refreshPreview(currentFilePath, next);
    }, delay);
    return () => window.clearTimeout(timer);
  }, [playing, loading, activeFrame, data?.frames_count, currentFilePath]);

  const handleCanvasClick = async (e: React.MouseEvent<HTMLImageElement>) => {
    if (!paintMode || !connected || loading || playing || !selectedLayer || !currentFilePath || !data?.width || !data?.height) return;
    const rect = e.currentTarget.getBoundingClientRect();
    const px = Math.floor(((e.clientX - rect.left) / rect.width) * data.width);
    const py = Math.floor(((e.clientY - rect.top) / rect.height) * data.height);
    if (px < 0 || py < 0 || px >= data.width || py >= data.height) return;

    setLoading(true);
    setError(null);
    try {
      const res = await callTool('app_paint_pixel', {
          file_path: currentFilePath,
          layer_name: selectedLayer,
          frame_number: activeFrame,
          x: px,
          y: py,
          hex_color: selectedColor,
      });
      const sc = res.structuredContent as SpritePreviewData | undefined;
      if (res.isError) {
        setError(sc?.error || 'Failed to paint pixel.');
      } else if (sc) {
        setData(sc);
      }
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setLoading(false);
    }
  };

  const handleCanvasMove = (e: React.MouseEvent<HTMLImageElement>) => {
    if (!data?.width || !data?.height) return;
    const rect = e.currentTarget.getBoundingClientRect();
    const px = Math.floor(((e.clientX - rect.left) / rect.width) * data.width);
    const py = Math.floor(((e.clientY - rect.top) / rect.height) * data.height);
    if (px >= 0 && py >= 0 && px < data.width && py < data.height) {
      setHoverPixel({ x: px, y: py });
    } else {
      setHoverPixel(null);
    }
  };

  const sendSummaryToChat = async () => {
    if (!appRef.current || !canMessage || !currentFilePath) return;
    await appRef.current.sendMessage({
      role: 'user',
      content: [
        {
          type: 'text',
          text: `Inspect and refine Aseprite sprite at "${currentFilePath}" (current layer: "${selectedLayer || 'Layer 1'}", frame ${activeFrame}).`,
        },
      ],
    });
  };

  const displayWidth = useMemo(() => {
    if (!data?.width) return 0;
    return data.width * zoom;
  }, [data?.width, zoom]);

  const displayHeight = useMemo(() => {
    if (!data?.height) return 0;
    return data.height * zoom;
  }, [data?.height, zoom]);

  return (
    <div className="studio">
      <div className="header">
        <div className="title-row">
          <strong>Aseprite Studio</strong>
          {data?.width && data?.height ? (
            <span className="badge">
              {data.width} × {data.height}
            </span>
          ) : null}
          {data?.color_mode ? <span className="badge">{data.color_mode}</span> : null}
          {loading ? <span className="badge">Syncing…</span> : null}
        </div>
        <div className="toolbar">
          <input
            className="input"
            type="text"
            value={pathInput}
            placeholder="Path to .aseprite file..."
            aria-label="Sprite path"
            onChange={(e) => setPathInput(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === 'Enter') void refreshPreview(pathInput, 1);
            }}
          />
          <button
            className="btn"
            disabled={!connected || !pathInput.trim() || loading}
            onClick={() => void refreshPreview(pathInput, 1)}
          >
            Load
          </button>
          {canMessage && currentFilePath ? (
            <button className="btn" onClick={() => void sendSummaryToChat()}>
              Ask Agent
            </button>
          ) : null}
        </div>
      </div>

      {error ? <div className="error-banner" role="alert">{error}</div> : null}

      {!data?.preview_data_url ? (
        <div className="card">
          <p style={{ margin: 0 }}>
            {data?.message ||
              'Enter a .aseprite file path above or run any Aseprite MCP tool to preview layers, frames, and palette in real time.'}
          </p>
        </div>
      ) : (
        <div className="workspace">
          <div className="canvas-panel">
            <div className="toolbar">
              {[2, 4, 8, 12, 16].map((z) => (
                <button
                  key={z}
                  className={`btn ${zoom === z ? 'active' : ''}`}
                  onClick={() => setZoom(z)}
                >
                  {z}x
                </button>
              ))}
              <button
                className={`btn ${showGrid ? 'active' : ''}`}
                onClick={() => setShowGrid((g) => !g)}
              >
                Grid
              </button>
              <button
                className={`btn ${paintMode ? 'active' : ''}`}
                onClick={() => setPaintMode((p) => !p)}
                title="Click pixels directly on the canvas to paint with the selected palette color"
              >
                {paintMode ? 'Pencil: ON' : 'Pencil: OFF'}
              </button>
              {(data.frames_count ?? 1) > 1 ? (
                <>
                  <button
                    className="btn"
                    disabled={loading}
                    onClick={() =>
                      void refreshPreview(
                        currentFilePath,
                        activeFrame <= 1 ? (data.frames_count ?? 1) : activeFrame - 1
                      )
                    }
                  >
                    ◀
                  </button>
                  <span className="badge">
                    Frame {activeFrame}/{data.frames_count}
                  </span>
                  <button
                    className="btn"
                    disabled={loading}
                    onClick={() =>
                      void refreshPreview(
                        currentFilePath,
                        activeFrame >= (data.frames_count ?? 1) ? 1 : activeFrame + 1
                      )
                    }
                  >
                    ▶
                  </button>
                  <button
                    className={`btn ${playing ? 'active' : ''}`}
                    onClick={() => setPlaying((p) => !p)}
                  >
                    {playing ? 'Pause' : 'Play'}
                  </button>
                </>
              ) : null}
            </div>

            <div className="canvas-stage">
              <div
                className="pixel-wrapper"
                style={{ width: displayWidth, height: displayHeight }}
              >
                <img
                  src={data.preview_data_url}
                  alt="Aseprite Sprite Preview"
                  className="pixel-img"
                  style={{
                    width: displayWidth,
                    height: displayHeight,
                    cursor: paintMode ? 'crosshair' : 'default',
                  }}
                  onMouseMove={handleCanvasMove}
                  onMouseLeave={() => setHoverPixel(null)}
                  onClick={handleCanvasClick}
                />
                {showGrid && zoom >= 4 ? (
                  <div
                    className="pixel-grid-overlay"
                    style={{ backgroundSize: `${zoom}px ${zoom}px` }}
                  />
                ) : null}
              </div>
            </div>

            <div className="status-bar">
              <span>{currentFilePath}</span>
              <span>
                {hoverPixel ? `Cursor: (${hoverPixel.x}, ${hoverPixel.y})` : 'Cursor: —'}
                {' · '}
                Active color: {selectedColor}
              </span>
            </div>
          </div>

          <div className="sidebar">
            <div className="card">
              <h3 className="card-title">Layers ({data.layers?.length ?? 0})</h3>
              <div className="layer-list">
                {(data.layers ?? []).map((layer) => (
                  <button
                    type="button"
                    key={layer.name}
                    className={`layer-item ${selectedLayer === layer.name ? 'selected' : ''}`}
                    disabled={!layer.is_editable || layer.is_group}
                    onClick={() => setSelectedLayer(layer.name)}
                  >
                    <span>
                      {layer.is_visible ? '👁 ' : '🚫 '}
                      {layer.name}
                    </span>
                    <span className="badge">{layer.cel_frames?.length ?? 0}c</span>
                  </button>
                ))}
              </div>
            </div>

            <div className="card">
              <h3 className="card-title">Palette ({data.palette?.length ?? 0})</h3>
              <div style={{ display: 'flex', alignItems: 'center', gap: 6, marginBottom: 8 }}>
                <input
                  type="color"
                  aria-label="Pixel color"
                  value={selectedColor.slice(0, 7)}
                  onChange={(e) => setSelectedColor(e.target.value.toUpperCase() + 'FF')}
                />
                <span className="badge">{selectedColor}</span>
              </div>
              <div className="palette-grid">
                {(data.palette ?? []).slice(0, 64).map((hex, idx) => (
                  <button
                    key={`${hex}-${idx}`}
                    className={`swatch ${selectedColor === hex ? 'selected' : ''}`}
                    style={{ backgroundColor: hex.slice(0, 7) }}
                    title={hex}
                    onClick={() => setSelectedColor(hex)}
                  />
                ))}
              </div>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
