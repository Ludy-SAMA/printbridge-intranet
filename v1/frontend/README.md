# PrintBridge Frontend

Vue 3 + Vite + TypeScript 前端，用于文件上传、打印预览和打印参数设置。

## 页面

- `/upload`：上传待打印文件。
- `/print/:fileId`：打印预览和参数设置。

## 主要能力

- 上传 PDF、DOCX、Excel、CSV、图片文件。
- 展示 PDF 预览。
- 配置代理打印机、份数、页码范围、单双面、纸张大小。
- 配置 Excel 打印方向、缩放模式、页边距。
- 将预览参数同步到后端，后端重新生成对应 PDF。

## 开发

```bat
npm install
npm run dev
```

开发服务通过 `vite.config.ts` 将 `/api` 代理到后端 `http://127.0.0.1:8080`。

## 构建

```bat
npm run build
```

构建产物输出到 `dist/`，由后端 FastAPI 在生产包中托管。
