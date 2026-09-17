App({
  globalData: {
    // 本地开发用 localhost；上线改成你的 https 域名
    apiBase: "http://127.0.0.1:8000",
    // DEV 模式下用一个固定 mock 用户
    mockUserId: "dev-user",
    remainingToday: 3,
  },

  onLaunch() {
    // 启动时拉一次剩余次数
    this.checkRemaining();
  },

  checkRemaining() {
    const { apiBase, mockUserId } = this.globalData;
    wx.request({
      url: `${apiBase}/auth/login`,
      method: "POST",
      header: { "X-Mock-User-Id": mockUserId },
      data: { code: "dev" },
      success: (res) => {
        if (res.data && res.data.remaining_today !== undefined) {
          this.globalData.remainingToday = res.data.remaining_today;
        }
      },
    });
  },
});
