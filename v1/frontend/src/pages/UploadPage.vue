<template>
  <div class="upload-container">
    <div class="header">
      <h1>PrintBridge</h1>
      <p class="subtitle">提交端上传，打印端代打</p>
    </div>
    <FileUploader @upload="onUpload" />
    <div v-if="error" class="msg error">{{ error }}</div>
  </div>
</template>

<script setup lang="ts">
import { ref } from 'vue'
import { useRouter } from 'vue-router'
import { uploadFile } from '../api/files'
import FileUploader from '../components/FileUploader.vue'

const router = useRouter()
const error = ref('')

async function onUpload(file: File) {
  error.value = ''
  try {
    const result = await uploadFile(file)
    router.push({ name: 'print', params: { fileId: result.file_id } })
  } catch (e: any) {
    error.value = e.message || '上传失败，请重试'
  }
}
</script>

<style scoped>
.upload-container {
  min-height: 100vh;
  display: flex; flex-direction: column;
  align-items: center; justify-content: center;
  padding: 20px;
}
.header { text-align: center; margin-bottom: 32px; }
.header h1 { font-size: 28px; font-weight: 700; }
.header .subtitle { font-size: 14px; color: #64748b; margin-top: 4px; }
.msg { margin-top: 16px; padding: 12px 20px; border-radius: 8px; font-size: 14px; }
.msg.error { background: #fef2f2; color: #991b1b; }
</style>
