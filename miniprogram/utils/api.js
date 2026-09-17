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
          const err = (res.data && res.data.detail) || `请求失败 ${res.statusCode}`;
          if (res.statusCode !== 429) {
            wx.showToast({ title: err, icon: "none" });
          }
          reject({ statusCode: res.statusCode, detail: err });
        }
      },
      fail(err) {
        wx.showToast({ title: "网络错误，请检查后端是否启动", icon: "none" });
        reject(err);
      },
    });
  });
}

function uploadPdf(filePath) {
  return new Promise((resolve, reject) => {
    wx.uploadFile({
      url: app.globalData.apiBase + "/api/parse-pdf",
      filePath: filePath,
      name: "file",
      header: {
        "X-Mock-User-Id": app.globalData.mockUserId,
      },
      success(res) {
        try {
          const data = JSON.parse(res.data);
          if (res.statusCode >= 200 && res.statusCode < 300) {
            resolve(data);
          } else {
            wx.showToast({
              title: data.detail || "解析失败",
              icon: "none",
            });
            reject(data);
          }
        } catch (e) {
          wx.showToast({ title: "解析返回格式错误", icon: "none" });
          reject(e);
        }
      },
      fail(err) {
        wx.showToast({ title: "上传失败，请检查后端", icon: "none" });
        reject(err);
      },
    });
  });
}

module.exports = {
  generate: (payload) => request("/api/generate", { method: "POST", data: payload }),
  history: () => request("/api/history"),
  deleteHistory: (id) => request("/api/history/" + id, { method: "DELETE" }),
  uploadPdf,
};
