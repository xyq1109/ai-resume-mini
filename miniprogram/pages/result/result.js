Page({
  data: {
    optimized: "",
    interview: "",
    remaining: 3,
  },

  onLoad() {
    const r = getApp().globalData.lastResult;
    if (!r) {
      wx.showToast({ title: "没有结果，请重新生成", icon: "none" });
      setTimeout(() => wx.navigateBack(), 1500);
      return;
    }
    this.setData({
      optimized: r.optimized_text || "",
      interview: r.interview_text || "",
      remaining: r.remaining_today,
    });
  },

  copyText(e) {
    const text = e.currentTarget.dataset.text;
    wx.setClipboardData({
      data: text,
      success: () => wx.showToast({ title: "已复制", icon: "success" }),
    });
  },

  goHome() {
    wx.switchTab({ url: "/pages/index/index" });
  },
});
