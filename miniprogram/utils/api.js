const app = getApp();

function request(path, { method = "GET", data = {} } = {}) {
  return new Promise((resolve, reject) => {
    wx.request({
      url: app.globalData.apiBase + path,
      method,
      data,
      header: {
        "X-Mock-User-Id": app.globalData.mockUserId,
      },
      success(res) {
        if (res.statusCode >= 200 && res.statusCode < 300) {
          resolve(res.data);
        } else {
          wx.showToast({
            title: (res.data && res.data.detail) || `请求失败 ${res.statusCode}`,
            icon: "none",
          });
          reject(res.data);
        }
      },
      fail(err) {
        wx.showToast({ title: "网络错误，请检查后端是否启动", icon: "none" });
        reject(err);
      },
    });
  });
}

module.exports = {
  generate: (payload) => request("/api/generate", { method: "POST", data: payload }),
  history: () => request("/api/history"),
};
