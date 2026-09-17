Page({
  data: {
    optimized: "",
    interview: "",
    reviewNotes: "",
    remaining: 3,
  },

  onLoad() {
    const r = getApp().globalData.lastResult;
    console.log("result 页面收到的数据:", r);
    if (!r) {
      wx.showToast({ title: "没有结果，请重新生成", icon: "none" });
      setTimeout(() => wx.navigateBack(), 1500);
      return;
    }
    this.setData({
      optimized: r.optimized_text || "",
      interview: r.interview_text || "",
      reviewNotes: r.review_notes || "",
      remaining: r.remaining_today,
    });
  },

  onOptimizedInput(e) {
    this.setData({ optimized: e.detail.value });
  },

  onInterviewInput(e) {
    this.setData({ interview: e.detail.value });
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

  onShareAppMessage() {
    return {
      title: "AI帮我优化了简历，你也来试试",
      path: "/pages/index/index",
    };
  },
});
