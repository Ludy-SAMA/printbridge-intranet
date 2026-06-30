import { createRouter, createWebHistory } from 'vue-router'

const router = createRouter({
  history: createWebHistory(),
  routes: [
    { path: '/', redirect: '/upload' },
    {
      path: '/upload',
      name: 'upload',
      component: () => import('../pages/UploadPage.vue'),
    },
    {
      path: '/print/:fileId',
      name: 'print',
      component: () => import('../pages/PrintPage.vue'),
      props: true,
    },
  ],
})

export default router
