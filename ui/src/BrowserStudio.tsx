import { type FormEvent, useCallback, useState } from 'react';
import { Client } from '@modelcontextprotocol/sdk/client/index.js';
import { StreamableHTTPClientTransport } from '@modelcontextprotocol/sdk/client/streamableHttp.js';
import { CallToolResultSchema, type CallToolResult } from '@modelcontextprotocol/sdk/types.js';
import AppView from './App';

function message(error: unknown) {
  return error instanceof Error ? error.message : String(error);
}

export default function BrowserStudio() {
  const [client, setClient] = useState<Client>();
  const [runtime, setRuntime] = useState<Record<string, unknown>>();
  const [opened, setOpened] = useState<CallToolResult>();
  const [busy, setBusy] = useState(false);
  const [status, setStatus] = useState('');
  const [error, setError] = useState('');
  const [source, setSource] = useState('');

  const call = useCallback(async (name: string, args: Record<string, unknown>) => {
    if (!client) throw new Error('Kết nối MCP trước khi thao tác.');
    const result = CallToolResultSchema.parse(await client.callTool({ name, arguments: args }));
    if (result.isError) {
      throw new Error(String(result.structuredContent?.error ?? 'Công cụ MCP báo lỗi.'));
    }
    if (typeof result.structuredContent?.file_path === 'string') setSource(result.structuredContent.file_path);
    return result;
  }, [client]);

  async function perform(action: () => Promise<void>) {
    setBusy(true);
    setStatus('');
    setError('');
    try {
      await action();
    } catch (err) {
      setError(message(err));
    } finally {
      setBusy(false);
    }
  }

  function connect(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = event.currentTarget;
    const token = String(new FormData(form).get('token') ?? '').trim();
    form.reset();
    void perform(async () => {
      const next = new Client({ name: 'aseprite-browser-studio', version: '1.0.0' });
      try {
        await next.connect(new StreamableHTTPClientTransport(new URL('/mcp', location.origin), {
          requestInit: { headers: { Authorization: `Bearer ${token}` } },
        }));
        const info = CallToolResultSchema.parse(await next.callTool({ name: 'get_runtime_info', arguments: {} }));
        if (info.isError || !info.structuredContent) {
          throw new Error(String(info.structuredContent?.error ?? 'Không đọc được phiên bản Aseprite.'));
        }
        setRuntime(info.structuredContent);
        setClient(next);
      } catch (err) {
        await next.close();
        throw err;
      }
    });
  }

  function create(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const fields = new FormData(event.currentTarget);
    void perform(async () => {
      const sprite = await call('create_sprite', {
        output_path: String(fields.get('path')).trim(), width: Number(fields.get('width')),
        height: Number(fields.get('height')), color_mode: fields.get('mode'), overwrite: false,
      });
      setOpened(sprite);
      setSource(String(sprite.structuredContent?.file_path ?? fields.get('path')));
      setStatus(`Đã tạo ${fields.get('path')}.`);
    });
  }

  function exportSprite(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const fields = new FormData(event.currentTarget);
    void perform(async () => {
      const result = await call('export_sprite', {
        file_path: source, output_path: String(fields.get('path')).trim(),
        scale: Number(fields.get('scale')), export_spritesheet: fields.has('sheet'), overwrite: false,
      });
      setStatus(`Đã xuất ${result.structuredContent?.output_path ?? fields.get('path')}.`);
    });
  }

  return (
    <main className="local-studio">
      <header className="local-top">
        <div><h1>Aseprite Studio</h1><p>Vẽ pixel, duyệt frame và xuất ảnh qua MCP.</p></div>
        {runtime ? (
          <div className="connection-info">
            <strong>{String(runtime.version)}</strong>
            <span>{String(runtime.workspace)}</span>
            <button className="btn" disabled={busy} onClick={() => void perform(async () => {
              await client?.close();
              setClient(undefined);
              setRuntime(undefined);
              setOpened(undefined);
              setSource('');
            })}>Ngắt kết nối</button>
          </div>
        ) : <span className="connection-off">Chưa kết nối</span>}
      </header>
      {!client && (
        <form className="card connect-card" onSubmit={connect}>
          <h2>Kết nối MCP trên máy này</h2>
          <label>Token phiên làm việc<input autoComplete="off" name="token" type="password" className="input" required /></label>
          <button type="submit" className="btn primary-btn" disabled={busy}>{busy ? 'Đang kết nối…' : 'Kết nối'}</button>
        </form>
      )}
      {error && <div className="error-banner" role="alert">{error}</div>}
      {status && <div className="local-status" role="status">{status}</div>}
      {client && (
        <>
          <div className="local-actions">
            <form className="card" onSubmit={create}>
              <h2>Tạo sprite</h2>
              <div className="local-fields">
                <label>Tên file<input className="input" name="path" defaultValue="sprite.aseprite" pattern=".+\.[aA][sS][eE][pP][rR][iI][tT][eE]" required /></label>
                <label>Rộng<input className="input" name="width" type="number" min="1" max="4096" defaultValue="32" required /></label>
                <label>Cao<input className="input" name="height" type="number" min="1" max="4096" defaultValue="32" required /></label>
                <label>Chế độ màu<select className="input" name="mode"><option value="rgba">RGBA</option><option value="indexed">Indexed</option><option value="grayscale">Grayscale</option></select></label>
              </div>
              <button className="btn primary-btn" disabled={busy}>Tạo sprite</button>
            </form>
            <form className="card" onSubmit={exportSprite}>
              <h2>Xuất ảnh</h2>
              <div className="local-fields">
                <label>Tên file<input className="input" name="path" defaultValue="sprite.png" required /></label>
                <label>Tỷ lệ<input className="input" name="scale" type="number" min="1" max="16" defaultValue="1" required /></label>
                <label className="check-field"><input name="sheet" type="checkbox" /> Sprite sheet + JSON</label>
              </div>
              <button className="btn" disabled={busy || !source}>Xuất sprite đang mở</button>
            </form>
          </div>
          <AppView localTool={call} opened={opened} />
        </>
      )}
    </main>
  );
}
