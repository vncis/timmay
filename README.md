# Tìm Máy — quét website nhà cung cấp & đấu giá, gửi kết quả về email

Anh mở trang Tìm Máy trên iPhone, nhập model và khoảng năm rồi bấm **TÌM MÁY**. Máy chủ của GitHub sẽ quét các website và gửi bảng kết quả kèm file Excel về email đã cài trong mục bí mật (Secrets).

**Bảo mật**
- Email nhận **không có trong code**. Nó nằm trong *Secrets* của GitHub, không ai xem được, kể cả khi kho để công khai. Chương trình chỉ gửi về đúng địa chỉ đó, trang web không có ô nào để đổi người nhận.
- Chỉ người có **token** mới bấm tìm được. Token chỉ lưu trên điện thoại của anh. Người lạ mở trang cũng không làm gì được.
- Nhật ký chạy trên GitHub chỉ ghi số lượng (bao nhiêu trang, bao nhiêu kết quả), không ghi link hay thông tin máy.

---

## 1. Tạo kho trên GitHub
1. Vào https://github.com/new, đặt tên kho là `tim-may`.
2. Chọn **Public**. Gói miễn phí chỉ bật được GitHub Pages cho kho Public. Người ngoài chỉ thấy code và file `links.txt`, không thấy email, kết quả hay token. Nếu không muốn ai thấy danh sách website, đừng ghi vào `links.txt`; hãy để danh sách trên điện thoại (xem mục 6).
3. Bấm **Create repository**.

## 2. Tải các file lên
Nên làm trên máy tính:
- Giải nén `tim-may.zip`, mở kho vừa tạo, bấm **uploading an existing file**, kéo **toàn bộ nội dung bên trong** thư mục `tim-may` vào, rồi bấm **Commit changes**.
- Phải có thư mục `.github` (thư mục ẩn). Trên Mac, bấm `Cmd + Shift + .` trong Finder để hiện thư mục ẩn trước khi kéo.
- Kiểm tra: ở ngoài cùng của kho phải có `index.html`, `icon.png`, `links.txt`, `requirements.txt`, thư mục `finder/` và file `.github/workflows/tim-may.yml`.
- Nếu kéo thư mục bị lỗi (HTTP 400), hãy tải **từng đợt**: đợt 1 là các file ngoài cùng, đợt 2 là các file trong `finder`, đợt 3 là file workflow (xem HUONG_DAN_UPLOAD.txt).

## 3. Cài email và tài khoản gửi thư (Secrets)
Vào kho → **Settings → Secrets and variables → Actions → New repository secret**, tạo lần lượt 5 secret:

| Tên | Giá trị |
|---|---|
| `MAIL_TO` | `tuan.tran@vncis.com` (email duy nhất nhận kết quả) |
| `SMTP_HOST` | `smtp.gmail.com` (Gmail / Google Workspace) hoặc `smtp.office365.com` (Microsoft 365) |
| `SMTP_PORT` | `587` |
| `SMTP_USER` | địa chỉ hộp thư dùng để **gửi** (có thể chính là tuan.tran@vncis.com) |
| `SMTP_PASS` | **Mật khẩu ứng dụng** của hộp thư gửi |

Lấy mật khẩu ứng dụng Gmail như sau: bật Xác minh 2 bước, vào https://myaccount.google.com/apppasswords, tạo một mật khẩu tên "Tim May" và dán dãy 16 ký tự vào `SMTP_PASS`.
Nếu không chắc @vncis.com dùng dịch vụ email nào, anh có thể dùng một Gmail riêng làm hộp thư gửi. Thư vẫn chỉ đến `MAIL_TO`.

## 4. Bật trang web (GitHub Pages)
Vào kho → **Settings → Pages**. Ở mục *Source*, chọn **Deploy from a branch**, nhánh `main`, thư mục **/ (root)**, rồi bấm **Save**.
Sau 1–2 phút, trang có địa chỉ `https://<tên-tài-khoản>.github.io/tim-may/`

## 5. Tạo token cho điện thoại
1. Mở https://github.com/settings/personal-access-tokens/new
2. *Token name*: `Tim May iPhone`. *Expiration*: chọn 1 năm.
3. *Repository access*: **Only select repositories**, chọn `tim-may`.
4. *Permissions*: mở **Repository permissions**, ở dòng **Actions** chọn **Read and write**.
5. Bấm **Generate token** và copy dãy `github_pat_...`

## 6. Dùng trên iPhone
1. Mở Safari, vào `https://<tên-tài-khoản>.github.io/tim-may/`
2. Phần cài đặt sẽ hiện ra (hoặc bấm ⚙︎). Dán token vào rồi bấm **Lưu & kiểm tra**.
3. Bấm nút Chia sẻ, chọn **Thêm vào Màn hình chính**. Từ đó trang mở như một ứng dụng.
4. Nhập model và năm, dán link hoặc chọn file `.txt`, rồi bấm **TÌM MÁY**. Mục "Các lần tìm gần đây" hiện trạng thái *Đang chạy* hoặc *Đã gửi email*.

Nếu để trống ô link, chương trình dùng file `links.txt` trong kho.

## 7. Mẹo tìm nhanh và đúng
- Link tốt nhất là **link trang kết quả tìm kiếm** của chính website đó. Anh tìm thử một model trên website, copy link, rồi thay tên model bằng `{model}`, ví dụ `https://site.com.au/search?q={model}`. Có thể dùng thêm `{year_from}` và `{year_to}`.
- Gõ `HD12` sẽ khớp `HD12VV` và `HD 12 VO` nhưng **không** khớp `HD120`.
- Máy không đọc được năm hiện dấu `?`.
- Nếu website nặng JavaScript mà không ra kết quả, bật **Dùng trình duyệt thật** trong Tuỳ chọn nâng cao.

## 8. Giới hạn
- Chương trình chạy trên máy chủ GitHub đặt tại Mỹ. Một số website chặn máy chủ, bắt đăng nhập hoặc có CAPTCHA; những trang đó sẽ được tính vào "lỗi tải trang" trong email.
- Mỗi website ghi thông tin một kiểu nên có lúc một cột bị trống. Khi đó anh mở link để xem trực tiếp.
- "Nước" là nơi máy đang nằm, không phải nước sản xuất. Cột SĐT chỉ lấy số **di động**; các sàn đấu giá thường chỉ để số tổng đài.
- Mỗi lần chỉ chạy một lượt tìm. Bấm thêm thì lượt sau xếp hàng chờ. Kho Public chạy GitHub Actions miễn phí.

---

## 9. Chạy trên máy tính văn phòng (khi sàn chặn máy chủ GitHub — lỗi 403)

Trên trang Tìm Máy chọn **🖥️ Máy văn phòng** → GitHub chuyển việc quét về máy tính Windows ở văn phòng, đi ra từ mạng Việt Nam như một người duyệt web bình thường (chậm, 3 giây/trang). Kết quả vẫn gửi về email như cũ. Không bảo đảm mọi sàn đều mở được, nhưng nhiều sàn chỉ chặn máy chủ chứ không chặn mạng văn phòng.

**Cài một lần trên máy tính văn phòng (khoảng 15 phút):**

1. **Cài Python cho mọi người dùng**: tải Python 3.12 tại https://www.python.org/downloads/ → chạy file cài → tick **Add python.exe to PATH** → chọn **Customize installation** → Next → tick **Install Python for all users** → Install.
2. **Bảo vệ kho**: vào kho → **Settings → Actions → General** → mục *Fork pull request workflows from outside collaborators* chọn **Require approval for all external contributors** → Save. (Để người lạ không thể chạy code trên máy anh.)
3. **Thêm máy văn phòng**: vào kho → **Settings → Actions → Runners → New self-hosted runner** → chọn **Windows**, **x64**.
4. Mở **PowerShell (Run as administrator)**, gõ `mkdir C:\actions-runner; cd C:\actions-runner`, rồi lần lượt dán các lệnh trong phần **Download** và **Configure** mà GitHub hiện ra.
5. Khi lệnh `config.cmd` hỏi:
   - *Enter the name of runner group*: bấm Enter
   - *Enter the name of runner*: gõ `vanphong` → Enter
   - *Enter any additional labels*: gõ **`vanphong`** → Enter  ← bắt buộc đúng chữ này
   - *Enter name of work folder*: bấm Enter
   - *Would you like to run the runner as service?*: gõ **Y** → Enter (để tự chạy mỗi khi bật máy)
   - *User account to use for the service*: bấm Enter
6. Quay lại trang **Runners** → thấy máy `vanphong` trạng thái **Idle** (màu xanh) là xong.

**Dùng hằng ngày:** chỉ cần máy tính văn phòng bật và có mạng (có thể khoá màn hình, không cần mở chương trình nào). Nếu máy tắt, yêu cầu sẽ nằm chờ đến khi máy bật lại.

**Tuỳ chọn:** muốn trang Tìm Máy báo trước "máy văn phòng đang tắt", sửa token (mục 5) → thêm quyền **Administration: Read-only**.

**Gỡ bỏ:** PowerShell (admin) → `cd C:\actions-runner` → `.\config.cmd remove` → dán mã GitHub đưa ra ở trang Runners.
