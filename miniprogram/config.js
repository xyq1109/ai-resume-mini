/**
 * 运行环境与接口地址。
 *
 * 小程序正式版只接受 https 合法域名（需在 mp.weixin.qq.com 配置并备案），
 * 所以接口地址必须按环境区分，不能再硬编码 127.0.0.1。
 */

// 生产环境接口地址（已备案 https 域名，小程序后台需配为 request/uploadFile 合法域名）
const PROD_API_BASE = "https://api.xyq6666.cn";
const DEV_API_BASE = "http://127.0.0.1:8004";

function currentEnv() {
  try {
    const info = wx.getAccountInfoSync();
    return (info && info.miniProgram && info.miniProgram.envVersion) || "develop";
  } catch (e) {
    return "develop";
  }
}

const env = currentEnv();
const isDev = env === "develop";

const apiBase = isDev ? DEV_API_BASE : PROD_API_BASE;

// 正式版/体验版必须走 HTTPS，配置写错时立刻报错而不是带着明文请求上线
if (!isDev && !apiBase.startsWith("https://")) {
  throw new Error("非开发环境必须使用 HTTPS 接口地址");
}

module.exports = {
  env,
  isDev,
  apiBase,
};
