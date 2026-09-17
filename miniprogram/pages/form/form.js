const api = require("../../utils/api");

Page({
  data: {
    jd: "",
    resume: "",
    loading: false,
  },

  onJdInput(e) {
    this.setData({ jd: e.detail.value });
  },
  onResumeInput(e) {
    this.setData({ resume: e.detail.value });
  },

  async submit() {
    const { jd, resume, loading } = this.data;
    if (loading) return;
    if (!jd.trim() || !resume.trim()) {
      wx.showToast({ title: "请把两段内容都填上", icon: "none" });
      return;
    }

    this.setData({ loading: true });
    wx.showLoading({ title: "AI 生成中...", mask: true });

    try {
      const result = await api.generate({
        jd_text: jd,
        resume_text: resume,
      });
      wx.hideLoading();
      this.setData({ loading: false });

      // 存到全局，结果页读取
      getApp().globalData.lastResult = result;
      getApp().globalData.remainingToday = result.remaining_today;

      wx.navigateTo({
        url: `/pages/result/result?id=${result.id}`,
      });
    } catch (e) {
      wx.hideLoading();
      this.setData({ loading: false });
    }
  },
});
