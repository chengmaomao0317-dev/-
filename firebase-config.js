// Firebase 設定（活動成效統計專用專案 campaign-da78e）
// 這段設定值本來就會公開在網頁上，不用保密；資料的保護靠 Firestore 權限規則。
// 白名單要跟 Firestore 規則裡的 isEditor() 一起改。
export const firebaseConfig = {
  apiKey: "AIzaSyANxp0o8jQLgE9WtxPkjA_eWJqOpuL2R8g",
  authDomain: "campaign-da78e.firebaseapp.com",
  projectId: "campaign-da78e",
  storageBucket: "campaign-da78e.firebasestorage.app",
  messagingSenderId: "489499407993",
  appId: "1:489499407993:web:4979684a6f526a497e06a8"
};
export const EDITORS = [
  'chengmaomao0317@gmail.com',
  'jatw14701@gmail.com',
  'lalueur.marketing@gmail.com',
];
