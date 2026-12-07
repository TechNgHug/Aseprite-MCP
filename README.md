# Aseprite MCP Server & Studio App

Headless **Model Context Protocol (MCP)** server for automating **Aseprite** pixel art creation, editing, palette management, sprite sheet export, and interactive inspection via an **MCP App** (`ui://aseprite/viewer.html`).

## Triển khai Aseprite Studio trên Windows

**Aseprite Studio** có hai giao diện. Studio cục bộ mở trong trình duyệt để tạo sprite, vẽ bằng chuột, duyệt frame và xuất file. Viewer MCP Apps mở trong các ứng dụng chat tương thích. Muốn AI vẽ theo prompt, kết nối ứng dụng chat ở [phần hướng dẫn MCP](#hướng-dẫn-gõ-prompt-để-ai-vẽ-bằng-aseprite). Studio cục bộ và ứng dụng chat có thể dùng chung thư mục `artifacts`.

### 1. Chuẩn bị máy chạy

1. Giữ dự án tại `D:\Aseprite MCP` hoặc cập nhật các đường dẫn tuyệt đối trong `config/clients.stdio.json` nếu chuyển thư mục. Cài Aseprite có hỗ trợ Lua lên máy chạy server. Giữ nguyên thư mục `bin` và dữ liệu đi kèm mỗi bản Aseprite.
2. Kiểm tra đường dẫn hai executable trong [config/aseprite-profiles.json](config/aseprite-profiles.json). Nếu chỉ có một bản, điền đúng đường dẫn cho profile sẽ dùng.
3. Cài Python 3.10+ rồi mở PowerShell tại thư mục dự án. Nếu đã có `.venv`, bỏ qua bước tạo mới và chạy lệnh cài dependencies khi `requirements.txt` thay đổi.

   ```powershell
   Set-Location -LiteralPath 'D:\Aseprite MCP'
   python -m venv .venv
   & '.\.venv\Scripts\python.exe' -m pip install -r requirements.txt
   ```

4. Kiểm tra có `ui\dist\studio.html` và `ui\dist\index.html`. Hai file HTML được đóng gói sẵn cùng dự án. Khi sửa giao diện hoặc khi các file build bị thiếu, cài Node.js 22+ rồi chạy:

   ```powershell
   Push-Location -LiteralPath 'D:\Aseprite MCP\ui'
   npm ci
   npm run build
   Pop-Location
   ```

   `studio.html` là giao diện cho trình duyệt. `index.html` là viewer trả về qua MCP Apps. Sau khi build, server Python phục vụ hai file này trực tiếp.

### 2. Khởi chạy Studio

Trong PowerShell, tạo token riêng cho phiên làm việc và chạy profile mới:

```powershell
Set-Location -LiteralPath 'D:\Aseprite MCP'
$env:ASEPRITE_MCP_TOKEN = & '.\.venv\Scripts\python.exe' -c 'import secrets; print(secrets.token_urlsafe(32))'
Set-Clipboard -Value $env:ASEPRITE_MCP_TOKEN
.\start-http.ps1 -Profile new -Studio
```

Giữ PowerShell mở. Mở [Studio bản mới](http://127.0.0.1:8766/studio), dán token từ clipboard vào ô **Token phiên làm việc** rồi chọn **Kết nối**. Giao diện sẽ hiện phiên bản Aseprite và đường dẫn workspace. Token chỉ dùng cho kết nối trong tab hiện tại. Khi tải lại trang, nhập lại token của tiến trình đang chạy.

Để mở bản cũ đồng thời, chạy các lệnh trên trong một cửa sổ PowerShell khác và đổi lệnh cuối thành `.\start-http.ps1 -Profile old -Studio`. Sau đó mở [Studio bản cũ](http://127.0.0.1:8765/studio). Tạo token riêng rồi dán token tương ứng ngay sau khi mở mỗi tab.

Nếu PowerShell chặn script hoặc cần thay cổng, có thể gọi Python trực tiếp trong terminal đã đặt token:

```powershell
& '.\.venv\Scripts\python.exe' mcp_cli.py --profile new --workspace 'D:\Aseprite MCP\artifacts' --transport streamable-http --port 8766 --studio
```

Tùy chọn `-Workspace` hoặc `--workspace` đổi thư mục mà Studio được phép truy cập. Với máy có đường dẫn executable khác, sửa profile hoặc dùng `--aseprite-path` khi gọi Python.

### 3. Kiểm tra sau khi khởi chạy

1. Kết nối Studio và kiểm tra phiên bản, workspace ở đầu trang.
2. Tạo `deploy-smoke.aseprite` ở kích thước `32 × 32`. Nếu đã dùng tên đó, chọn tên mới.
3. Chọn layer, màu và bật **Pencil**, sau đó bấm một vị trí trên canvas. Với sprite nhiều frame, dùng nút chuyển frame hoặc **Play** để xem chuyển động. Muốn mở sprite có sẵn, nhập tên tương đối trong workspace ở ô đường dẫn rồi bấm **Load**.
4. Nhập `deploy-smoke.png` ở mục **Xuất ảnh**, chọn **Xuất sprite đang mở** rồi kiểm tra PNG trong workspace. Để xuất sprite sheet, nhập tên `.png` khác và chọn **Sprite sheet + JSON**. Studio yêu cầu tên mới nếu đích đã tồn tại.
5. Nếu client AI kết nối qua HTTP, dùng cùng cổng với đường dẫn `/mcp` và header `Authorization: Bearer <token>`. [Cấu hình HTTP mẫu cho Gemini CLI](config/clients.http.example.json). Trong chat, gọi `get_runtime_info` trước khi chạy [prompt vẽ thử](#6-prompt-vẽ-thử-chỉnh-sửa-và-tạo-animation).

### 4. Vận hành, nâng cấp và kết nối từ xa

- **Chạy `stdio` cho Claude Desktop hoặc Gemini CLI.** Dùng [cấu hình có sẵn](config/clients.stdio.json). Client tự khởi chạy server khi cần và có thể chạy riêng với Studio. Hai bên đọc cùng các file đã lưu. Bấm **Load** lại trong Studio sau khi chat sửa file.
- **Chạy ChatGPT qua Secure MCP Tunnel.** Thực hiện [các bước cấp quyền và gắn tunnel](#5-kết-nối-chatgpt-bằng-secure-mcp-tunnel). Tunnel khởi chạy MCP trên máy Windows có Aseprite. Giữ tiến trình tunnel chạy và dùng `get_runtime_info` trong ChatGPT để kiểm tra kết nối sau mỗi lần đổi profile. Đường dẫn `/studio` dành cho trình duyệt trên máy chạy server.
- **Dùng Claude web hoặc Gemini web trên máy tính.** Cấu hình một portal HTTPS cho hai bản Aseprite. Bắt đầu từ [điều kiện tài khoản và hướng dẫn triển khai](#mcp-cho-claude-web-và-gemini-trên-windows).
- **Dừng và khởi động lại.** Nhấn `Ctrl+C` trong terminal của HTTP hoặc tunnel tương ứng. Để nâng cấp, giữ bản sao `artifacts` và cấu hình đã chỉnh, cập nhật mã nguồn, cài lại dependencies nếu cần, build UI rồi khởi động lại. Chạy lại kiểm tra ở mục 3 sau khi nâng cấp.
- **Chuyển sang máy khác.** Chuyển dự án và các sprite cần dùng, cài lại `.venv` trên máy đích, cập nhật đường dẫn executable và cấu hình client. Kết nối HTTP của dự án nghe tại `127.0.0.1`. Nếu cần dùng từ một dịch vụ cloud, dùng phương án tunnel riêng bên trên để tiến trình Aseprite tiếp tục chạy trên máy chứa executable và sprite.

Nếu Studio trả `503`, build lại UI ở mục 1. Nếu cổng đang được dùng, chạy `Get-NetTCPConnection -LocalPort 8766 -State Listen` để kiểm tra, hoặc chọn cổng mới bằng `-Port` và mở URL tương ứng. Nếu URL mở được nhưng kết nối báo `401`, lấy token từ đúng terminal chạy cổng đó. Đọc thêm [các lỗi thường gặp](#8-xử-lý-lỗi-thường-gặp) nếu client AI chưa thấy công cụ.

## Hướng dẫn: gõ prompt để AI vẽ bằng Aseprite

Phần này dành cho người dùng Windows với dự án tại `D:\Aseprite MCP`. Chọn ứng dụng bạn muốn gõ prompt trong mục lục.

### Mục lục hướng dẫn

- [1. Hiểu cách hoạt động và chọn phiên bản](#1-hiểu-cách-hoạt-động-và-chọn-phiên-bản)
- [2. Kiểm tra các file cần thiết](#2-kiểm-tra-các-file-cần-thiết)
- [3. Kết nối Claude Desktop](#3-kết-nối-claude-desktop)
- [4. Kết nối Gemini CLI](#4-kết-nối-gemini-cli)
- [Triển khai MCP cho Claude web và Gemini trên Windows](#mcp-cho-claude-web-và-gemini-trên-windows)
  - [Kết nối Claude web](#kết-nối-claude-web)
  - [Cài Gemini trên desktop và kết nối tài khoản](#dùng-gemini-trên-desktop-windows)
- [5. Kết nối ChatGPT bằng Secure MCP Tunnel](#5-kết-nối-chatgpt-bằng-secure-mcp-tunnel)
- [6. Prompt vẽ thử, chỉnh sửa và tạo animation](#6-prompt-vẽ-thử-chỉnh-sửa-và-tạo-animation)
- [7. Mở kết quả trong Aseprite](#7-mở-kết-quả-trong-aseprite)
- [8. Xử lý lỗi thường gặp](#8-xử-lý-lỗi-thường-gặp)

### 1. Hiểu cách hoạt động và chọn phiên bản

Luồng sử dụng: **bạn gõ prompt → ứng dụng chat gọi công cụ MCP → Aseprite chạy Lua ở chế độ batch → file ảnh được lưu → chat nhận kết quả/preview**.

Hai kết nối được cấu hình sẵn:

- `aseprite-old`: Aseprite **1.3.2-dev**, executable tại `D:\aseprite_old\build\bin\aseprite.exe`.
- `aseprite-new`: Aseprite **1.3.18.6-dev**, executable tại `D:\aseprite\build-aseprite\bin\aseprite.exe`.

Nên bắt đầu với `aseprite-new`. Ghi rõ tên kết nối trong prompt để AI chọn đúng phiên bản. Muốn dùng bản cũ, thay `aseprite-new` bằng `aseprite-old`.

**Giới hạn hiện tại:** MCP chỉnh sửa file đã lưu trên ổ đĩa. Nó chưa vẽ trực tiếp từng nét vào tài liệu chưa lưu trong cửa sổ Aseprite. Bạn không cần mở cửa sổ Aseprite để AI tạo file; sau khi AI hoàn thành, mở file bằng Aseprite để xem/chỉnh sửa tiếp. Không nên kỳ vọng cửa sổ đang mở tự cập nhật theo từng lời nhắn.

Các file do cấu hình mẫu tạo ra nằm trong:

```text
D:\Aseprite MCP\artifacts
```

Ví dụ `slime.aseprite` trong prompt tương ứng với `D:\Aseprite MCP\artifacts\slime.aseprite`. Muốn AI chỉnh một file có sẵn, hãy sao chép file đó vào thư mục này trước. Nên dùng bản sao cho tài liệu quan trọng vì các lệnh chỉnh sửa có thể lưu đè.

### 2. Kiểm tra các file cần thiết

1. Mở File Explorer, vào `D:\Aseprite MCP`.
2. Kiểm tra có các file/thư mục sau:
   - `.venv\Scripts\python.exe`.
   - `mcp_cli.py`, `server.py`, `requirements.txt`.
   - `config\clients.stdio.json` và `config\aseprite-profiles.json`.
3. Kiểm tra hai executable Aseprite ở đường dẫn trong phần 1. Nếu đã di chuyển chúng, sửa đường dẫn tương ứng trong [config/aseprite-profiles.json](config/aseprite-profiles.json).
4. Nếu môi trường Python đã được cài trong quá trình triển khai, không cần tạo lại. Nếu chưa có `.venv`, mở PowerShell và chạy:

   ```powershell
   Set-Location -LiteralPath 'D:\Aseprite MCP'
   python -m venv .venv
   & '.\.venv\Scripts\python.exe' -m pip install -r requirements.txt
   ```

5. Có thể kiểm tra cú pháp lệnh khởi chạy bằng:

   ```powershell
   Set-Location -LiteralPath 'D:\Aseprite MCP'
   & '.\.venv\Scripts\python.exe' mcp_cli.py --help
   ```

Nếu thấy danh sách tùy chọn `--profile`, `--workspace`, `--transport`, bước kiểm tra CLI đã thành công. Đây chưa phải kiểm tra kết nối chat; bước đó được thực hiện bằng `get_runtime_info` sau khi cấu hình client.

### 3. Kết nối Claude Desktop

Các bước này dành cho **Claude Desktop trên Windows**, không phải chỉ mở trang Claude trong trình duyệt.

1. Mở Claude Desktop và đăng nhập.
2. Vào **Settings → Developer → Edit Config**. Tên/vị trí menu có thể thay đổi theo phiên bản ứng dụng. File cấu hình MCP cục bộ trên Windows là:

   ```text
   %APPDATA%\Claude\claude_desktop_config.json
   ```

   Bạn có thể nhấn `Win + R`, nhập `%APPDATA%\Claude`, nhấn Enter rồi mở file bằng trình soạn thảo văn bản. Nếu thư mục/file chưa tồn tại, ưu tiên mở mục cấu hình từ Claude Desktop; khi tạo file thủ công, bảo đảm tên kết thúc bằng `.json`, không phải `.json.txt`.

3. Mở [config/clients.stdio.json](config/clients.stdio.json). Nội dung cấu hình cho máy hiện tại:

   ```json
   {
     "mcpServers": {
       "aseprite-old": {
         "command": "D:/Aseprite MCP/.venv/Scripts/python.exe",
         "args": ["D:/Aseprite MCP/mcp_cli.py", "--profile", "old", "--workspace", "D:/Aseprite MCP/artifacts"]
       },
       "aseprite-new": {
         "command": "D:/Aseprite MCP/.venv/Scripts/python.exe",
         "args": ["D:/Aseprite MCP/mcp_cli.py", "--profile", "new", "--workspace", "D:/Aseprite MCP/artifacts"]
       }
     }
   }
   ```

4. Nếu file cấu hình đang trống hoặc chỉ có `{}`, dán toàn bộ JSON ở trên. Nếu đã có cấu hình khác, sao lưu file rồi thêm **hai mục `aseprite-old` và `aseprite-new` bên trong `mcpServers` hiện có**. Không tạo thêm khóa `mcpServers` thứ hai và không xóa các mục cũ. Chú ý dấu phẩy giữa các mục; JSON không chấp nhận dấu phẩy sau mục cuối.
5. Lưu file. Thoát hoàn toàn Claude Desktop, kể cả biểu tượng dưới khay hệ thống bằng **Quit**, rồi mở lại.
6. Mở một cuộc trò chuyện mới. Kiểm tra danh sách công cụ/kết nối của cuộc trò chuyện có `aseprite-old` và `aseprite-new`; bật kết nối nếu giao diện yêu cầu. Với `stdio`, Claude tự khởi chạy server, **không cần chạy `start-http.ps1`**.
7. Gửi prompt kiểm tra:

   > Sử dụng kết nối aseprite-new. Hãy thực sự gọi công cụ get_runtime_info và báo lại phiên bản Aseprite, executable cùng thư mục làm việc. Chưa cần tạo hoặc sửa ảnh.

8. Cho phép sử dụng công cụ nếu Claude hỏi. Kết quả đúng phải có:
   - `profile`: `new`.
   - `version`: `Aseprite 1.3.18.6-dev`.
   - `workspace`: `D:\Aseprite MCP\artifacts`.
   - `mode`: `saved-files-batch-cli`.
9. Nếu kết quả đúng, chuyển tới phần 6 để vẽ. Nếu chỉ nhận được đoạn giải thích hoặc mã giả mà không có cuộc gọi công cụ, kiểm tra lại kết nối đang bật và thử trong cuộc trò chuyện mới.

Tham khảo [hướng dẫn MCP cục bộ / Claude Desktop](https://modelcontextprotocol.io/docs/develop/connect-local-servers).

### 4. Kết nối Gemini CLI

Các bước này dành cho **Gemini CLI**. Cấu hình này không tự thêm MCP vào mọi giao diện Gemini trên web/điện thoại.

1. Nếu chưa cài Gemini CLI, làm theo [hướng dẫn cài đặt chính thức](https://geminicli.com/docs/get-started/installation/), rồi đăng nhập theo hướng dẫn của CLI.
2. Mở file cấu hình người dùng:

   ```text
   C:\Users\Admin\.gemini\settings.json
   ```

   Nếu tên người dùng Windows khác, đường dẫn tương ứng là `%USERPROFILE%\.gemini\settings.json`. Có thể dùng `.gemini\settings.json` bên trong dự án nếu chỉ muốn cấu hình cho dự án đó.

3. Sao lưu cấu hình hiện có. Thêm hai mục server từ [config/clients.stdio.json](config/clients.stdio.json) vào `mcpServers`, giống bước cấu hình Claude. Giữ nguyên các thiết lập đăng nhập và server khác. Nếu file mới hoàn toàn, dùng toàn bộ JSON mẫu.
4. Khởi động lại Gemini CLI bằng lệnh `gemini` trong terminal.
5. Gõ `/mcp` để xem danh sách server và công cụ. Kiểm tra hai kết nối Aseprite đã kết nối được. Nếu dùng quy tắc cho phép/chặn MCP trong Gemini, bảo đảm hai tên server không bị chặn.
6. Gửi prompt `get_runtime_info` ở phần 3, rồi đối chiếu phiên bản/workspace.
7. Gửi prompt vẽ ở phần 6. Chấp nhận yêu cầu gọi công cụ theo cơ chế xác nhận của CLI.

Không cần chạy server HTTP khi dùng mẫu `stdio`. Xem [tài liệu MCP của Gemini CLI](https://geminicli.com/docs/tools/mcp-server/) để kiểm tra các mục cấu hình theo phiên bản CLI đang dùng.

### MCP cho Claude web và Gemini trên Windows

| Bạn muốn gõ prompt ở đâu? | Cách kết nối |
| --- | --- |
| **Claude web** tại `claude.ai` | Thêm URL HTTPS của portal vào **Connectors**. Một connector dùng được cho cả hai bản Aseprite. |
| **Gemini trên desktop Windows** | Cài Gemini web thành ứng dụng bằng Chrome. Google hiện hỗ trợ custom MCP trên Gemini web và di động. Ứng dụng Windows cài bằng `GeminiSetup.exe` chưa nằm trong danh sách này. |
| **Gemini ở Việt Nam** | Tại ngày 04/12/2026, Google yêu cầu người dùng custom apps ở Hoa Kỳ, từ 18 tuổi, dùng tài khoản Google cá nhân, bật History và dùng tiếng Anh. Nếu bạn ở Việt Nam, chọn [Gemini CLI](#4-kết-nối-gemini-cli) để vẽ ngay trên máy, hoặc dùng Claude web theo hướng dẫn dưới đây. |

Kiểm tra điều kiện Gemini trước khi tạo tunnel nếu đây là ứng dụng duy nhất bạn định dùng. [Điều kiện và nền tảng hỗ trợ của Google](https://support.google.com/gemini/answer/17209137?hl=en) · [Ứng dụng Gemini chính thức cho Windows](https://support.google.com/gemini/answer/18263854?hl=en)

#### 1. Chạy hai bản Aseprite trên máy Windows

Luồng kết nối là **ứng dụng chat → portal HTTPS đăng nhập qua Cloudflare Access → tunnel → MCP cục bộ → Aseprite**. Bạn cần máy chạy Aseprite, một tên miền đang hoạt động trong Cloudflare, quyền cấu hình DNS và Cloudflare Zero Trust với một phương thức đăng nhập. Ví dụ bên dưới dùng `example.com` để minh họa. Thay bằng tên miền của bạn ở mọi bước. [Điều kiện tạo MCP portal](https://developers.cloudflare.com/cloudflare-one/access-controls/ai-controls/mcp-portals/#prerequisites)

1. Hoàn thành [bước chuẩn bị máy](#1-chuẩn-bị-máy-chạy). Nếu đang chạy Studio cho cùng profile, dùng tiến trình và token đang có hoặc dừng tiến trình đó trước khi dùng cổng tương ứng.
2. Mở PowerShell, tạo token cho **bản mới**, sao chép vào trình quản lý mật khẩu với tên `ase-new`, rồi giữ server chạy.

   ```powershell
   Set-Location -LiteralPath 'D:\Aseprite MCP'
   $env:ASEPRITE_MCP_TOKEN = & '.\.venv\Scripts\python.exe' -c 'import secrets; print(secrets.token_urlsafe(32))'
   Set-Clipboard -Value $env:ASEPRITE_MCP_TOKEN
   .\start-http.ps1 -Profile new
   ```

3. Mở PowerShell **thứ hai**, chạy lại khối trên và đổi dòng cuối thành `.\start-http.ps1 -Profile old`. Lưu token thứ hai với tên `ase-old`. Mỗi server dùng một token riêng. Khi khởi động lại, nạp lại đúng token đã lưu hoặc cập nhật token mới trong portal.

#### 2. Tạo tunnel HTTPS cho hai cổng MCP

1. Trong PowerShell **thứ ba**, cài `cloudflared`, đăng nhập Cloudflare, chọn tên miền rồi tạo tunnel. Nếu Windows chưa nhận lệnh sau khi cài, mở lại PowerShell.

   ```powershell
   winget install --id Cloudflare.cloudflared --exact
   cloudflared tunnel login
   cloudflared tunnel create aseprite-mcp
   ```

2. Ghi lại UUID và đường dẫn file thông tin xác thực `.json` từ kết quả. Sao chép [mẫu cấu hình hai profile](config/cloudflared.example.yml) ra thư mục người dùng. Trong file vừa sao chép, thay `YOUR-TUNNEL-UUID`, thay toàn bộ giá trị `credentials-file` bằng đường dẫn thực tế và đổi hai hostname sang tên miền của bạn.

   ```powershell
   Set-Location -LiteralPath 'D:\Aseprite MCP'
   $cfg = Join-Path $env:USERPROFILE '.cloudflared\aseprite-mcp.yml'
   if (!(Test-Path -LiteralPath $cfg)) {
       Copy-Item -LiteralPath '.\config\cloudflared.example.yml' -Destination $cfg -ErrorAction Stop
   }
   notepad $cfg
   ```

3. Đóng trình soạn thảo sau khi lưu. Kiểm tra quy tắc, tạo DNS cho hai hostname đã điền và khởi chạy tunnel. Giữ terminal này mở khi dùng chat.

   ```powershell
   cloudflared tunnel --config "$cfg" ingress validate
   cloudflared tunnel --config "$cfg" ingress rule https://ase-new.example.com/mcp
   cloudflared tunnel --config "$cfg" ingress rule https://ase-new.example.com/studio
   cloudflared tunnel route dns aseprite-mcp ase-new.example.com
   cloudflared tunnel route dns aseprite-mcp ase-old.example.com
   cloudflared tunnel --config "$cfg" run aseprite-mcp
   ```

4. Trong terminal khác, chạy `curl.exe -i https://ase-new.example.com/mcp`, rồi thử với `ase-old`. Cả hai phải trả `401 Unauthorized` khi thiếu token. Đổi đường dẫn thành `/studio` phải trả `404`. Mẫu chỉ chuyển tiếp đúng đường dẫn `/mcp` và đặt Host nội bộ đúng cổng mà SDK chấp nhận. [Tạo tunnel trên Cloudflare](https://developers.cloudflare.com/cloudflare-one/networks/connectors/cloudflare-tunnel/do-more-with-tunnels/local-management/create-local-tunnel/) · [Kiểm tra quy tắc định tuyến](https://developers.cloudflare.com/tunnel/features/locally-managed-tunnels/configuration-file/)

#### 3. Tạo một portal để chat chọn được cả hai bản

1. Trong Cloudflare Zero Trust, mở **Access controls → MCP Portals → MCP servers → Add MCP server**. Tạo hai mục theo bảng. Ở từng mục, chọn xác thực **Bearer**, nhập giá trị token đã lưu của đúng profile và thêm chính sách **Allow** cho email được phép dùng. Trường bearer nhận token thô. Người có token này có thể gọi trực tiếp hostname nguồn, nên chỉ lưu token trong trình quản lý mật khẩu và trường bí mật của Cloudflare.

   | Server ID | HTTP URL nguồn | Token | Cổng trên Windows |
   | --- | --- | --- | --- |
   | `new` | `https://ase-new.example.com/mcp` | `ase-new` | 8766 |
   | `old` | `https://ase-old.example.com/mcp` | `ase-old` | 8765 |

2. Chờ cả hai mục hiện **Ready**. Chọn **Add server portal**, đặt tên **Aseprite**, chọn một hostname thứ ba, ví dụ `art.example.com`, và thêm hai server. Chọn chính sách **Allow** cho đúng email ở cấp portal. Giữ chế độ liệt kê công cụ trực tiếp và lưu portal. Client sẽ thấy tên theo dạng `new_get_runtime_info`, `old_get_runtime_info`.
3. Trong **Edit portal → Advanced settings → Allowed redirect URIs**, thêm `https://claude.ai/api/mcp/auth_callback` nếu dùng Claude. Với Gemini, cho phép URI chuyển hướng của ứng dụng do Google cấp trong luồng liên kết tài khoản, đối chiếu đúng hostname và đường dẫn theo hướng dẫn OAuth của Google. Lưu thay đổi. **URL để nhập trong ứng dụng chat là** `https://art.example.com/mcp`. Người dùng đăng nhập với Cloudflare Access tại portal. [Thiết lập và xác thực portal](https://developers.cloudflare.com/cloudflare-one/access-controls/ai-controls/mcp-portals/) · [Các URI chuyển hướng của Google](https://developers.google.com/connected-apps/mcp/oauth)

#### Kết nối Claude web

1. Đăng nhập **claude.ai** bằng trình duyệt. Tài khoản cá nhân mở **Customize → Connectors → + Add → Add custom connector**. Với Team hoặc Enterprise, người có quyền quản lý thêm connector từ **Organization settings → Connectors → Add → Custom → Web**.
2. Đặt tên **Aseprite**, nhập URL **portal** kết thúc bằng `/mcp`, chọn **Continue**. Chọn đăng nhập OAuth (**Sign in now**), dùng đăng ký tự động (**Register automatically**) nếu được hỏi về OAuth client. Portal xử lý đăng nhập, nên để trống phần **Request headers**.
3. Chọn **Add** hoặc **Connect**, đăng nhập bằng email trong chính sách Access, chọn hai server và hoàn tất. Thành viên workspace mở **Customize → Connectors → Aseprite → Connect** để liên kết tài khoản của mình.
4. Tạo chat mới. Ở nút **+ → Connectors**, bật **Aseprite**, rồi gửi prompt kiểm tra bên dưới. [Hướng dẫn custom connector của Anthropic](https://support.claude.com/en/articles/11175166-get-started-with-custom-connectors-using-remote-mcp)

#### Dùng Gemini trên desktop Windows

1. Nếu tài khoản đáp ứng điều kiện ở bảng trên, mở **gemini.google.com** trong Chrome và đăng nhập. Để có cửa sổ Gemini riêng trong Start/taskbar, chọn **⋮ → Cast, save, and share → Install page as app**, rồi mở ứng dụng web vừa cài. Bạn cũng có thể thực hiện toàn bộ các bước ngay trong tab. [Cài web app bằng Chrome](https://support.google.com/chrome/answer/9658361?hl=en)
2. Trong Gemini web, mở **Settings → Connected Apps**. Một số giao diện đặt mục này trong **Personal Intelligence → Connected Apps**. Tìm **Custom apps → Add a custom app**, nhập URL **portal** `https://art.example.com/mcp` và chọn **Next**.
3. Hoàn tất liên kết qua trang đăng nhập Cloudflare Access bằng email đã cho phép, chọn hai server nếu được hỏi. Trong chat mới, gõ **@** rồi chọn đúng custom app vừa thêm. Chấp thuận thao tác ghi khi Gemini hiển thị yêu cầu. Nếu thiếu mục **Custom apps**, kiểm tra lại nền tảng, khu vực, loại tài khoản, History và ngôn ngữ trước khi đổi cấu hình server. [Các bước kết nối và gọi custom app của Google](https://support.google.com/gemini/answer/17209137?hl=en)

#### Thử kết nối và vẽ từ chat

1. Trong Claude, bật connector. Trong Gemini, chọn app bằng **@**. Gửi: **“Call new_get_runtime_info and old_get_runtime_info. Show the profile, Aseprite version and workspace returned by each tool.”** Đối chiếu `new` với `1.3.18.6-dev` và `old` với `1.3.2-dev` nếu dùng hai executable của dự án này.
2. Gửi tiếp: **“Use the new Aseprite tools to create a transparent 32×32 sprite named cloud-star.aseprite. Draw a yellow pixel-art star, export cloud-star.png, and show the preview. Use overwrite=false when creating and exporting. If either name exists, choose a fresh name.”**
3. Mở file mà công cụ trả về trong `D:\Aseprite MCP\artifacts`. Để kiểm tra bản cũ đọc được cùng sprite, yêu cầu **“Use old_get_sprite_info on the sprite you just saved and report its dimensions.”**

| Triệu chứng | Kiểm tra |
| --- | --- |
| Hostname nguồn trả 502 hoặc tunnel offline | Kiểm tra máy Windows còn chạy, terminal tunnel còn mở, profile đang nghe đúng cổng 8765/8766 và tên DNS khớp file YAML. |
| Server chưa **Ready**, trả 401 hoặc 421 | Với 401 trong lúc Cloudflare đồng bộ, cập nhật bearer của đúng profile. Với 421, đối chiếu `originRequest.httpHostHeader` với mẫu. Chọn **Sync capabilities** sau khi sửa. |
| Đăng nhập xong vẫn không thấy tool | Kiểm tra email trong chính sách của cả server và portal, URL chat là hostname portal, và server đã được chọn trong phiên. Nếu báo `redirect_uri`, đối chiếu URI của client với allowlist **của portal**. |
| Muốn ngắt truy cập | Ngắt connector trong Claude hoặc Gemini. Để dừng cả hai, nhấn `Ctrl+C` trong terminal tunnel. Nếu cần thu hồi token nguồn, đổi token của profile, khởi động lại server và cập nhật secret trên Cloudflare. |

### 5. Kết nối ChatGPT bằng Secure MCP Tunnel

ChatGPT cần một kết nối mà dịch vụ có thể truy cập, chẳng hạn **Secure MCP Tunnel**. Dán cấu hình Claude vào ChatGPT hoặc nhập đường dẫn `.exe` không tạo được kết nối. Phần này dùng tunnel tới server `stdio` trên máy Windows; không cần công khai cổng HTTP của dự án.

**Điều kiện:** tài khoản/workspace của bạn phải có quyền thêm custom MCP và sử dụng tunnel. Dự án không cung cấp tài khoản, tunnel ID hoặc runtime key. Nếu giao diện tài khoản không có các tùy chọn tương ứng, cần kiểm tra quyền với quản trị viên hoặc chọn cách Claude/Gemini CLI ở trên.

#### Bước 1: chuẩn bị tunnel-client và quyền tài khoản

1. Mở [kho tunnel-client chính thức của OpenAI](https://github.com/openai/tunnel-client). Cài bản Windows theo hướng dẫn tại đó.
2. Mở terminal mới và chạy:

   ```powershell
   tunnel-client help quickstart
   ```

3. Làm theo quickstart để chọn đúng Platform organization / ChatGPT workspace, tạo hoặc chọn tunnel và cung cấp runtime credentials bằng cơ chế lưu bí mật hoặc biến môi trường được hướng dẫn. Không dán khóa vào chat hoặc commit vào repository.
4. Có thể bắt đầu với **một tunnel cho `aseprite-new`**. Chỉ tạo tunnel thứ hai khi muốn kết nối thêm bản cũ. Hai tiến trình độc lập phải dùng hai tunnel ID khác nhau.

#### Bước 2: cấu hình tunnel cho bản mới

Trong PowerShell, chạy các lệnh sau sau khi đã có credentials. Thay `YOUR_NEW_TUNNEL_ID` bằng tunnel ID thật của bạn; đây là ID, không phải API key:

```powershell
$mcpCommand = '"D:/Aseprite MCP/.venv/Scripts/python.exe" "D:/Aseprite MCP/mcp_cli.py" --profile new --workspace "D:/Aseprite MCP/artifacts"'
tunnel-client init --sample sample_mcp_stdio_local --profile aseprite-new --tunnel-id YOUR_NEW_TUNNEL_ID --mcp-command $mcpCommand
tunnel-client doctor --profile aseprite-new --explain
tunnel-client run --profile aseprite-new
```

Nếu `doctor` báo thiếu credentials, quyền hoặc liên kết workspace, xử lý theo thông báo trước khi tiếp tục. Giữ terminal chạy `tunnel-client run` mở trong thời gian sử dụng MCP. Mỗi tunnel chỉ chạy một runtime đang hoạt động.

#### Bước 3: thêm kết nối trong ChatGPT

1. Mở phần **Plugins / custom MCP** của ChatGPT theo [hướng dẫn kết nối hiện tại](https://developers.openai.com/plugins/deploy/connect-chatgpt). Tên/vị trí menu có thể thay đổi theo tài khoản và phiên bản giao diện.
2. Chọn **Add custom MCP server** và đặt tên dễ nhận biết, ví dụ `Aseprite New`.
3. Trong phần **Connection**, chọn **Tunnel**, rồi chọn tunnel vừa tạo hoặc nhập tunnel ID của nó.
4. Hoàn thành các mục xác thực/xác nhận mà giao diện yêu cầu. Lưu/tạo plugin và kiểm tra danh sách công cụ có `get_runtime_info`, `create_sprite`, `draw_pixels`, `export_sprite`.
5. Cài/bật plugin cho cuộc trò chuyện. Mở chat mới, dùng `@` để chọn plugin nếu giao diện hỗ trợ cách chọn này.
6. Gửi prompt gọi `get_runtime_info` ở phần 3. Sau khi xác nhận đúng bản mới và workspace, dùng prompt vẽ ở phần 6, thay tên kết nối bằng tên bạn đã đặt trong ChatGPT khi cần.

#### Bước 4: thêm bản cũ nếu cần

Trong terminal khác, dùng tunnel ID khác:

```powershell
$mcpCommand = '"D:/Aseprite MCP/.venv/Scripts/python.exe" "D:/Aseprite MCP/mcp_cli.py" --profile old --workspace "D:/Aseprite MCP/artifacts"'
tunnel-client init --sample sample_mcp_stdio_local --profile aseprite-old --tunnel-id YOUR_OLD_TUNNEL_ID --mcp-command $mcpCommand
tunnel-client doctor --profile aseprite-old --explain
tunnel-client run --profile aseprite-old
```

Lặp lại bước thêm custom MCP trong ChatGPT với tên `Aseprite Old`. Prompt kiểm tra phải trả về `profile: old` và `Aseprite 1.3.2-dev`.

Các bước tunnel/tài khoản phải được kiểm chứng trên tài khoản thực tế của bạn; kết quả test local của dự án không chứng minh đã kết nối tài khoản ChatGPT thành công. Hướng HTTP ở phần kỹ thuật bên dưới dành cho client hỗ trợ URL/header phù hợp, không thay thế các bước cấp quyền tunnel này.

### 6. Prompt vẽ thử, chỉnh sửa và tạo animation

Chỉ thực hiện sau khi `get_runtime_info` trả về đúng phiên bản. Thay tên kết nối nếu bạn đã đặt tên khác trong client. Chọn tên file mới nếu không muốn lưu đè file cũ.

**Tạo ảnh đầu tiên:**

> Sử dụng aseprite-new và thực sự gọi các công cụ MCP. Tạo sprite RGBA 32×32, nền trong suốt, vẽ một nhân vật slime xanh theo phong cách pixel art. Tách layer Body, Eyes và Highlight. Lưu thành slime.aseprite, xuất thêm slime.png và hiển thị preview. Hoàn thành việc tạo file, không chỉ giải thích cách làm. Nếu công cụ báo lỗi, hãy đọc lỗi, sửa tham số rồi thử lại.

Kết quả mong đợi là file `artifacts\slime.aseprite` và `artifacts\slime.png`, kèm báo cáo thành công. Preview có thể xuất hiện dưới dạng ảnh; viewer tương tác chỉ hiện nếu client hỗ trợ MCP Apps. Chất lượng hình vẽ phụ thuộc model và cách model sử dụng các công cụ; không chỉ phụ thuộc việc kết nối MCP thành công.

**Chỉnh sửa file vừa tạo:**

> Tiếp tục dùng aseprite-new để chỉnh slime.aseprite. Đầu tiên gọi get_sprite_info để xem các layer. Đổi thân sang tím, giữ nguyên mắt và highlight, lưu lại slime.aseprite rồi xuất lại slime.png. Hãy thực sự chỉnh file bằng MCP.

**Tạo animation:**

> Dùng aseprite-new tạo animation nhún nhẹ 4 frame cho slime.aseprite. Giữ lại các layer, mỗi frame 120 ms, tạo tag Idle và xuất slime_idle.gif. Lưu cả file .aseprite để tôi có thể sửa tiếp trong Aseprite.

**Dùng bản cũ để kiểm tra:**

> Sử dụng aseprite-old. Gọi get_runtime_info để xác nhận phiên bản, sau đó kiểm tra slime.aseprite và báo kích thước, layer, số frame, thời lượng từng frame cùng các tag. Chưa sửa file.

Đọc chéo sprite đơn giản giữa hai bản đã được kiểm thử; không nên suy ra mọi tính năng/file của bản mới đều tương thích ngược với bản cũ.

### 7. Mở kết quả trong Aseprite

1. Đợi AI báo các công cụ đã hoàn thành thành công.
2. Mở `D:\aseprite\build-aseprite\bin\aseprite.exe` để dùng bản mới, hoặc `D:\aseprite_old\build\bin\aseprite.exe` để dùng bản cũ.
3. Chọn **File → Open**, vào `D:\Aseprite MCP\artifacts`, mở `slime.aseprite`.
4. Mở file `.aseprite` để tiếp tục sửa layer/frame. Dùng `.png` hoặc `.gif` khi cần xem/xuất kết quả ngoài Aseprite.
5. Sau mỗi lần AI chỉnh tiếp, đóng và mở lại file trong Aseprite để đọc bản mới trên ổ đĩa. Nếu đang có thay đổi thủ công chưa lưu, lưu ra **tên khác** trước khi đóng; không lưu bản đang mở cũ đè lên file AI vừa sửa.

Khóa file của MCP phối hợp giữa các server MCP, không khóa thao tác lưu từ giao diện Aseprite. Khi AI đang sửa một file, hãy đợi hoàn thành trước khi tự lưu file đó.

### 8. Xử lý lỗi thường gặp

**Không thấy `aseprite-old` / `aseprite-new` trong client:** kiểm tra đúng file cấu hình của ứng dụng; kiểm tra JSON, hai đường dẫn Python/script, và việc đã thoát/mở lại ứng dụng. Nếu đã có `mcpServers`, phải thêm mục vào đó thay vì tạo khóa trùng. Với Gemini, gõ `/mcp` để kiểm tra trạng thái.

**Server disconnected / không khởi chạy:** mở PowerShell tại thư mục dự án, chạy lệnh `mcp_cli.py --help` ở phần 2. Nếu báo thiếu module, cài lại dependencies bằng đúng `.venv\Scripts\python.exe`. Nếu Python/script nằm ở vị trí khác, cập nhật `command` và `args` trong cấu hình client. Có thể thử khởi chạy thủ công:

```powershell
Set-Location -LiteralPath 'D:\Aseprite MCP'
& '.\.venv\Scripts\python.exe' mcp_cli.py --profile new --workspace 'D:\Aseprite MCP\artifacts'
```

Server `stdio` có thể đứng chờ đầu vào mà không in giao diện; đó không phải một cuộc trò chuyện. Nhấn `Ctrl+C` để dừng lần thử thủ công rồi dùng client MCP. Nếu có traceback/lỗi startup, xử lý thông báo đó trước.

**`AsepriteNotFoundError`:** kiểm tra executable còn tồn tại và sửa [config/aseprite-profiles.json](config/aseprite-profiles.json), sau đó khởi động lại kết nối.

**`Path must be inside the configured workspace`:** đưa file vào `D:\Aseprite MCP\artifacts` và dùng tên tương đối, ví dụ `slime.aseprite`. Các đường dẫn `..` thoát ra ngoài hoặc symlink/junction trỏ ra ngoài workspace sẽ bị từ chối.

**AI chỉ trả lời văn bản hoặc đưa code:** yêu cầu gọi `get_runtime_info` trước; xác nhận kết nối/plugin đã được bật trong chat hiện tại và chấp nhận yêu cầu sử dụng công cụ. Chỉ có mô tả cách vẽ không chứng minh file đã được tạo.

**Có file nhưng không thấy thay đổi trong cửa sổ Aseprite:** kiểm tra đúng đường dẫn và mở lại file từ ổ đĩa theo phần 7. MCP chưa đồng bộ trực tiếp với tài liệu chưa lưu trong cửa sổ.

**HTTP báo `401 Unauthorized`:** token của client phải khớp `ASEPRITE_MCP_TOKEN` của đúng tiến trình HTTP. Nếu token được tạo lại khi mở terminal khác, cập nhật client cho khớp. Token của server cũ và mới có thể khác nhau. Với cấu hình `stdio`, không cần bước token HTTP.

**HTTP báo `421` hoặc Studio báo `400 Invalid host header`:** dùng endpoint `http://127.0.0.1:8765/mcp` cho script khởi chạy profile cũ hoặc `http://127.0.0.1:8766/mcp` cho profile mới. Nếu đã chọn cổng riêng bằng `--port`, dùng cổng đó. Với kết nối ChatGPT từ xa, dùng tunnel riêng ở phần 5.

**ChatGPT không thấy tunnel hoặc không gọi được công cụ:** kiểm tra đúng organization/workspace, quyền sử dụng tunnel, `tunnel-client doctor --profile aseprite-new --explain`, và terminal `tunnel-client run` còn hoạt động. Không nhập `localhost` của máy Windows vào ô endpoint cloud rồi kỳ vọng ChatGPT truy cập được.

Các phần tiếp theo là tài liệu kỹ thuật, danh sách công cụ và cách kiểm thử dành cho người phát triển.

## Architecture

```text
Aseprite MCP/
├── server.py                  # 20 tools + standard image previews + MCP App resource
├── mcp_cli.py                 # Fixed-version profiles, stdio / authenticated local HTTP
├── file_access.py             # Workspace boundary + cross-process file locks
├── config/                    # Executable profiles and client connection examples
├── models.py                  # Strict Pydantic v2 input/hex validation schemas
├── aseprite_runner.py         # Cross-platform ASEPRITE_PATH resolver + safe temp .lua runner
├── lua_templates/             # Modular Lua scripts executed via `aseprite -b --script <tmp.lua>`
│   ├── common.lua
│   ├── create_sprite.lua.tmpl
│   ├── add_layer_and_cel.lua.tmpl
│   ├── draw_pixels.lua.tmpl
│   ├── draw_primitive.lua.tmpl
│   ├── apply_palette.lua.tmpl
│   ├── export_sprite.lua.tmpl
│   ├── get_sprite_info.lua.tmpl
│   ├── render_preview.lua.tmpl
│   ├── add_or_duplicate_frame.lua.tmpl
│   ├── set_frame_duration.lua.tmpl
│   ├── create_animation_tag.lua.tmpl
│   ├── shift_cel_content.lua.tmpl
│   ├── generate_tween_frames.lua.tmpl
│   ├── apply_outline.lua.tmpl
│   ├── add_drop_shadow.lua.tmpl
│   ├── generate_particle_burst.lua.tmpl
│   └── draw_motion_trail.lua.tmpl
├── ui/                        # Shared React viewer and standalone browser Studio
│   ├── dist/index.html        # MCP Apps viewer at ui://aseprite/viewer.html
│   └── dist/studio.html       # Local browser interface at /studio with --studio
├── tests/                     # Lua syntax, MCP schema/mock, and real Aseprite CLI tests
└── requirements.txt
```

## Available MCP Tools

1. `create_sprite(width, height, color_mode, output_path, overwrite=True)` — Create a new `.aseprite` file (`rgba`, `indexed`, or `grayscale`).
2. `add_layer_and_cel(file_path, layer_name, frame_number=1)` — Create/select a layer and ensure an empty cel at the target frame.
3. `draw_pixels(file_path, layer_name, frame_number, pixels)` — Batch-draw `{x, y, hex_color}` pixels on a layer/frame.
4. `draw_primitive(file_path, layer_name, shape, coords, hex_color, fill=False, frame_number=1)` — Draw `rect`, `circle`, or `line` shapes using Aseprite's native tools.
5. `apply_palette(file_path, colors)` — Override the sprite palette with custom hex colors.
6. `export_sprite(file_path, output_path, scale=1, export_spritesheet=False, overwrite=True)` — Export to `.png`, `.gif`, or packed sprite sheet PNG + JSON metadata with crisp nearest-neighbor scaling.
7. `get_sprite_info(file_path)` — Inspect canvas dimensions, color mode, layers, `frame_durations` (ms), `tags`, and palette colors as JSON.
8. `add_or_duplicate_frame(file_path, source_frame=None, insert_at=None)` — Insert a new empty frame or duplicate an existing frame (all layer cels).
9. `set_frame_duration(file_path, frame_durations)` — Set per-frame display durations in milliseconds.
10. `create_animation_tag(file_path, tag_name, from_frame, to_frame, ani_dir="forward")` — Tag animation segments (`Idle`, `Walk`, `Attack`) with playback direction (`forward`, `reverse`, `pingpong`).
11. `shift_cel_content(file_path, layer_name, frame_number, dx, dy, wrap=False)` — Shift cel pixels along X/Y for bobbing, recoil, or wrapping background scroll.
12. `generate_tween_frames(file_path, layer_name, start_frame, end_frame, steps, effect, target_hex_color=None)` — Auto-generate intermediate frames (`fade`, `slide`, `flash_color`).
13. `apply_outline(file_path, layer_name, frame_number=None, hex_color="#000000", connectivity="4-way", inner=False)` — Apply 4-way or 8-way outer/inner pixel outlines.
14. `add_drop_shadow(file_path, source_layer, shadow_layer="Shadow", frame_number=None, offset_x=0, offset_y=2, hex_color="#1a1a2e", opacity=128, flatten_oval=False)` — Generate silhouette or flattened-oval shadows below `source_layer`.
15. `generate_particle_burst(file_path, layer_name, start_frame, num_frames, origin_x, origin_y, particle_count, colors, preset, seed=None)` — Procedural multi-frame pixel particle bursts (`explosion`, `sparks`, `dust`, `magic_aura`).
16. `draw_motion_trail(file_path, source_layer, trail_layer="MotionTrail", frame_number=1, trail_steps=3, hex_color="#00f5d4")` — Sample prior frames into a tinted fading motion trail layer.
17. `open_sprite_viewer(file_path=None, frame_number=1)` — Open **Aseprite Studio** in the Antigravity side pane or sidebar.
18. `get_runtime_info()` — Report the fixed executable, version, profile, workspace and operating mode.

Two additional app tools (`app_inspect_sprite`, `app_paint_pixel`) support the interactive viewer: **20 tools total**. Tools return JSON/text and standard MCP PNG image content; the HTML viewer is optional and requires an MCP Apps-compatible host. App visibility metadata is a UI hint, not an authorization boundary.

Set `overwrite=false` in create/export calls to preserve existing files, including the sprite-sheet JSON. Clients that support MCP Prompts can select **Draw a pixel-art sprite** (`draw_sprite_workflow`) and provide `subject` plus an optional `output_path`. This prepares instructions for the model. The client then makes the usual MCP tool calls to do the work.

## Setup

Requires Python 3.10+ and an Aseprite build with Lua scripting. This checkout is tested on Windows with Python 3.14, Aseprite 1.3.2-dev and 1.3.18.6-dev. Install dependencies:

```powershell
python -m venv .venv
& .\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

### Two fixed Aseprite versions

`config/aseprite-profiles.json` contains the executable paths for this computer:

- `old`: `D:/aseprite_old/build/bin/aseprite.exe` (1.3.2-dev)
- `new`: `D:/aseprite/build-aseprite/bin/aseprite.exe` (1.3.18.6-dev)

Both use the same Python code. Each server process stays attached to its selected executable. There is no global version-switch tool. Edit the profile paths if you move Aseprite; `--profiles-file` selects another profile file. `--aseprite-path` overrides the selected executable. Without either option, `ASEPRITE_PATH` and automatic OS discovery remain supported.

### Claude Desktop, Gemini CLI and local MCP clients

Merge the `mcpServers` entries in **config/clients.stdio.json** into your client's existing configuration, preserving its other entries:

- Claude Desktop: `%APPDATA%/Claude/claude_desktop_config.json` on Windows (Developer / Edit Config).
- Gemini CLI: `~/.gemini/settings.json` or the project's `.gemini/settings.json`.
- Antigravity or another stdio MCP host: use its MCP server configuration screen/file.

The example uses absolute paths for this checkout and creates two connections, `aseprite-old` and `aseprite-new`. On another computer update the Python and `mcp_cli.py` paths and the workspace path. Restart/reconnect the client after merging the entries.

No provider API keys are required by this MCP server: the host application manages model access. Model families are independent of Aseprite version selection. Gemini CLI support does not imply every Gemini consumer chat surface supports arbitrary local MCP servers.

Example prompts:

- "Use aseprite-new. First call get_runtime_info, then create hero.aseprite, 32 by 32 RGBA, and export hero.png."
- "Use aseprite-old to inspect hero.aseprite and list its layers and frame durations."

The configured workspace is `D:/Aseprite MCP/artifacts`. Relative sprite paths such as `hero.aseprite` are relative to that workspace, regardless of the client's working directory. Absolute paths are accepted only inside the workspace. Copy existing sprites there before editing them.

### Authenticated Streamable HTTP

HTTP is for local MCP clients or a separately secured upstream gateway. It binds only to `127.0.0.1`, at `/mcp`, and refuses to start without a workspace and `ASEPRITE_MCP_TOKEN`. Tokens are read from the environment, never command-line arguments or logs.

In each terminal, set a private token. This command generates one without printing it:

```powershell
$env:ASEPRITE_MCP_TOKEN = & .\.venv\Scripts\python.exe -c "import secrets; print(secrets.token_urlsafe(32))"
.\start-http.ps1 -Profile old
# A separate terminal with its own token:
# .\start-http.ps1 -Profile new
```

Default endpoints:

- old: `http://127.0.0.1:8765/mcp`
- new: `http://127.0.0.1:8766/mcp`

The portable launch command is:

```powershell
& .\.venv\Scripts\python.exe mcp_cli.py --profile new --workspace ./artifacts --transport streamable-http --port 8766
```

`config/clients.http.example.json` is a Gemini CLI HTTP example. Replace the token placeholder locally with the token for each server. Keep credential-bearing copies outside version control (`*.local.json` is ignored). Clients using a different configuration schema need the same URL and `Authorization: Bearer <token>` header in their own schema. HTTP and stdio expose the same tools.

The Windows process authenticates upstream requests with a bearer token. For Claude web and eligible Gemini web accounts, the [remote deployment guide](#mcp-cho-claude-web-và-gemini-trên-windows) configures HTTPS, OAuth sign-in at the portal, and routing to each loopback endpoint.

### ChatGPT: Secure MCP Tunnel

The recommended path is a **private Secure MCP Tunnel targeting stdio**, one tunnel for each Aseprite version. This keeps the Windows MCP process private and uses tunnel access controls instead of exposing local HTTP.

1. Install the official `tunnel-client` for Windows and run `tunnel-client help quickstart`. Use your own authorized Platform organization / ChatGPT workspace and runtime credentials. Availability and permissions depend on your account.
2. Create/select two distinct tunnel IDs. Keep runtime keys in the environment or the client's supported secret storage, not in this repository.
3. Configure two stdio profiles. The following example prepares the old version; replace `YOUR_OLD_TUNNEL_ID` with your actual ID:

```powershell
$mcpCommand = '"D:/Aseprite MCP/.venv/Scripts/python.exe" "D:/Aseprite MCP/mcp_cli.py" --profile old --workspace "D:/Aseprite MCP/artifacts"'
tunnel-client init --sample sample_mcp_stdio_local --profile aseprite-old --tunnel-id YOUR_OLD_TUNNEL_ID --mcp-command $mcpCommand
tunnel-client doctor --profile aseprite-old --explain
tunnel-client run --profile aseprite-old
```

4. Repeat with `--profile new` inside the command, tunnel profile `aseprite-new`, and a **different** tunnel ID. Keep one runtime active per tunnel.
5. In the supported ChatGPT custom MCP/plugin settings, choose **Tunnel**, select the corresponding tunnel, review discovered tools, and add the connection. Call `get_runtime_info` to verify the chosen executable before editing sprites.

The local server and examples are implemented here. Tunnel creation, credentials and ChatGPT account connection require the account owner's setup; they are not provisioned or verified by installing this repository. Do not substitute a localhost URL into a cloud connector field.

Official references (checked 2026-12-04):

- [ChatGPT connection and testing](https://developers.openai.com/plugins/deploy/connect-chatgpt)
- [Official tunnel client](https://github.com/openai/tunnel-client)
- [Gemini CLI MCP configuration](https://geminicli.com/docs/tools/mcp-server/)
- [Local MCP / Claude Desktop configuration](https://github.com/modelcontextprotocol/modelcontextprotocol/blob/main/docs/docs/2026-07-28/develop/connect-local-servers.mdx)

## File access and concurrent clients

With `--workspace` / `ASEPRITE_MCP_WORKSPACE`, all model-supplied source/output paths are resolved and checked before use, including traversal and existing symlink/junction targets. Exported sprite-sheet JSON is constrained too. The server only edits saved files with batch Lua scripts; it does not control unsaved desktop documents.

OS-backed file locks serialize an entire edit and preview across server processes sharing the same user TEMP directory, including the old and new profiles. Operations lock source and destination paths in stable order and wait up to 60 seconds per lock. These locks coordinate MCP processes, not the Aseprite GUI or unrelated programs. Avoid manually saving the same file during an MCP edit. Treat the workspace as trusted local storage: filesystem changes by another program during a call are outside this boundary, and aliases through hard links are not a supported synchronization mechanism.

For backward compatibility, direct stdio launches without a workspace retain unrestricted local paths. Use the supplied restricted configuration for AI clients. Tool annotations distinguish reads from writes; write tools may overwrite sprite files, so work on copies of valuable originals.

## Verification

Run the full suite for each executable. Separate temporary roots make the runs repeatable; no provider credentials are required:

```powershell
New-Item -ItemType Directory -Path .test-runs -Force | Out-Null
$env:ASEPRITE_PATH = 'D:/aseprite_old/build/bin/aseprite.exe'
& .\.venv\Scripts\python.exe -m pytest -q --basetemp=.test-runs/old
$env:ASEPRITE_PATH = 'D:/aseprite/build-aseprite/bin/aseprite.exe'
& .\.venv\Scripts\python.exe -m pytest -q --basetemp=.test-runs/new
```

Tests cover Lua generation, validation/error serialization, cleanup, workspace escapes, multi-process locking, authentication and real MCP stdio/HTTP workflows (create, draw, export, inspect runtime, discover UI resource and reject invalid calls). Without a real Aseprite executable, the integration tests skip. On Windows, the path-escape test uses a directory junction if symlink privileges are unavailable. Existing CLI workflows cover animation, tweening, palette, sprite-sheet export and VFX. Consumer AI client interfaces and tunnel enrollment need separate account-level acceptance checks.

### Optional Studio and viewer rebuild

`ui/dist/index.html` contains the MCP Apps viewer and `ui/dist/studio.html` contains the browser Studio. To rebuild both after UI edits:

```powershell
cd ui
npm ci
npm run build
```

Core tools and PNG previews do not depend on the host rendering this HTML resource.
"# Aseprite-MCP" 
