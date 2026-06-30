# PrintBridge / Intranet Print Bridge

一个用于两个隔离内网之间提交打印任务的 Web 打印代理系统。

用户在提交网络通过浏览器上传文件并设置打印参数，打印网络代理主机负责文件预览、转换和调用本机打印机完成打印。系统不打通两个网络，只在应用层做文件上传与打印代理。

## 功能概览

- 文件上传：支持 PDF、DOCX、XLSX、XLS、CSV、JPG、PNG。
- 打印预览：上传后统一转换为 PDF，在浏览器中预览。
- Excel 打印适配：支持 A4 纵向/横向、页边距、缩放、适配所有列/整页。
- Excel 转换链路：优先使用 WPS 表格 COM，其次 LibreOffice，最后 Microsoft Excel COM。
- 打印执行：最终打印 PDF，默认使用 SumatraPDF 静默打印。
- 打印参数：支持打印机选择、份数、页码范围、单双面、纸张大小。
- 安全边界：支持提交网络 IP 白名单，运行时文件定期清理。

## 推荐部署模型

```text
提交网络用户浏览器
  |
  | 访问打印代理主机 Web 服务
  v
打印网络代理主机
  |
  | 本机调用 WPS/LibreOffice 转 PDF
  | 本机调用 SumatraPDF 打印 PDF
  v
打印网络打印机
```

代理主机可以是双网卡电脑，但不应开启网络桥接或路由转发。提交网络只访问代理主机的 Web 服务端口，不能直接访问打印网络打印机。

## 代码结构

```text
.
├─ v1/
│  ├─ backend/                   # FastAPI 后端
│  │  ├─ app/
│  │  │  ├─ api/                 # HTTP API
│  │  │  ├─ middleware/          # IP 白名单等中间件
│  │  │  ├─ services/            # 转换、打印、清理服务
│  │  │  ├─ config.py
│  │  │  ├─ main.py
│  │  │  └─ models.py
│  │  ├─ tests/                  # 后端单元测试
│  │  ├─ config.yaml             # 运行配置模板
│  │  └─ requirements.txt
│  ├─ frontend/                  # Vue 3 + Vite 前端
│  └─ PrintBridge.spec           # PyInstaller 打包配置
└─ CHANGELOG.md
```

## 开发环境

### 后端

```bat
cd v1\backend
python -m venv venv
call venv\Scripts\activate.bat
pip install -r requirements.txt
python -m app.main
```

默认访问地址：

```text
http://127.0.0.1:8080/upload
```

### 前端

```bat
cd v1\frontend
npm install
npm run dev
```

前端开发服务默认通过 `vite.config.ts` 代理 `/api` 到后端。

## 生产构建

```bat
cd v1\frontend
npm run build

cd ..
python -m PyInstaller --noconfirm PrintBridge.spec
```

打包前建议确认：

- 打印代理主机已安装 WPS 表格，且能正常打开 Excel 文件。
- 已安装或随包放置 SumatraPDF。
- `v1/backend/config.yaml` 中的 `sumatra_pdf_path` 指向真实路径。
- 如需限制提交网络访问范围，配置 `allowed_subnets`。

## 配置说明

`v1/backend/config.yaml` 是可直接编辑的运行配置模板。

关键项：

- `server.host` / `server.port`：Web 服务监听地址和端口。
- `security.allowed_subnets`：提交网络 IP 白名单，空数组表示允许所有。
- `printer.proxy_host_name`：页面显示的打印代理主机名称。
- `tools.libreoffice_path`：LibreOffice 路径，作为 WPS 不可用时的转换兜底。
- `tools.sumatra_pdf_path`：SumatraPDF 路径，用于静默打印 PDF。
- `storage.*`：上传文件、预览文件和 SQLite 数据库路径。

## 测试

```bat
cd v1\backend
python -m unittest discover -s tests

cd ..\frontend
npm run build
```

## 当前关键设计

Excel 不直接交给浏览器打印，也不建议直接让 WPS 打印。推荐链路是：

```text
Excel -> WPS/LibreOffice 转 PDF -> 浏览器预览 PDF -> SumatraPDF 打印 PDF
```

这样能保证“预览看到什么，实际打印什么”，并降低 Office/WPS 弹窗、激活状态、打印设置差异带来的风险。
