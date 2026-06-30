# 更新记录

## 2026-06-30 - GitHub 整理版

### 新增

- Excel 文件支持通过 WPS 表格 COM 转换为 PDF。
- Excel 打印设置支持 A4 纵向/横向、页边距、缩放模式、自定义缩放。
- 新增后端单元测试，覆盖 Excel 转换、配置读取、预览缓存、打印参数等关键路径。
- 新增 PyInstaller 打包配置 `v1/PrintBridge.spec`。
- 新增根目录 README，说明部署模型、开发启动、生产构建和关键设计。

### 调整

- Excel 转换顺序调整为：WPS 表格 -> LibreOffice -> Microsoft Excel。
- Excel 最终打印链路调整为：先转 PDF，再由 SumatraPDF 静默打印。
- 前端打印页面增加 WPS 风格的布局、缩放、页边距设置。
- `/api/files/preview` 增加 `no-store` 缓存头，避免浏览器复用旧 PDF。
- 打包环境优先读取 exe 同级 `config.yaml`，便于部署后修改配置。

### 修复

- 修复打包后静态资源缓存导致新包访问旧 `PrintPage-*.js` 的问题。
- 修复 Office 未激活/已卸载时 Excel COM 转换失败的问题。
- 修复 Excel COM 设置 `Visible` / `DisplayAlerts` 异常会中断转换的问题。
- 修复 Excel 宽表 A4 纵向/横向预览右侧裁切的问题。
- 修复配置中旧乱码主机名可能显示到前端的问题。
- 修复 `config.yaml` 中本机路径和旧 IP 段不适合作为 GitHub 默认配置的问题。

### 验证

- `python -m unittest discover -s tests`
- `npm run build`
- WPS 真实转换冒烟：宽 Excel -> 横向 A4 PDF。
- 打包版 exe 冒烟：上传 Excel、生成预览、横向 A4、PDF 禁缓存。
