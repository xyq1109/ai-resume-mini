const config = require("./config");

const TOKEN_KEY = "auth_token";

App({
  globalData: {
    apiBase: config.apiBase,
    token: "",
    remainingToday: 3,
    lastResult: null,
  },

  onLaunch() {
    this.globalData.token = wx.getStorageSync(TOKEN_KEY) || "";
    this.ensureLogin();
  },

  /**
   * 登录：wx.login 拿 code -> 后端换 JWT -> 存本地。
   * 已持有 token 时不重复登录，避免每次启动都打一次微信接口。
   */
  ensureLogin(force = false) {
    if (this.globalData.token && !force) {
      return this.refreshRemaining();
    }

    return new Promise((resolve, reject) => {
      wx.login({
        success: (res) => {
          if (!res.code) {
            reject(new Error("未取得登录 code"));
            return;
          }
          wx.request({
            url: `${this.globalData.apiBase}/auth/login`,
            method: "POST",
            data: { code: res.code },
            success: (loginRes) => {
              if (loginRes.statusCode >= 200 && loginRes.statusCode < 300) {
                const token = (loginRes.data && loginRes.data.token) || "";
                this.globalData.token = token;
                wx.setStorageSync(TOKEN_KEY, token);
                if (loginRes.data && loginRes.data.remaining_today !== undefined) {
                  this.globalData.remainingToday = loginRes.data.remaining_today;
                }
                resolve(token);
              } else {
                reject(new Error("登录失败"));
              }
            },
            fail: reject,
          });
        },
        fail: reject,
      });
    });
  },

  refreshRemaining() {
    return new Promise((resolve) => {
      wx.request({
        url: `${this.globalData.apiBase}/auth/me`,
        method: "GET",
        header: config.isDev
          ? { "X-Mock-User-Id": "dev-user" }
          : { Authorization: `Bearer ${this.globalData.token}` },
        success: (res) => {
          if (res.data && res.data.remaining_today !== undefined) {
            this.globalData.remainingToday = res.data.remaining_today;
          }
          resolve();
        },
        fail: () => resolve(),
      });
    });
  },

  clearToken() {
    this.globalData.token = "";
    wx.removeStorageSync(TOKEN_KEY);
  },
});
