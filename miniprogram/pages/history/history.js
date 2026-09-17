const api = require("../../utils/api");

Page({
  data: {
    list: [],
  },

  onShow() {
    this.load();
  },

  async load() {
    try {
      const data = await api.history();
      this.setData({ list: data });
    } catch (e) {}
  },

  tapItem(e) {
    const item = e.currentTarget.dataset.item;
    getApp().globalData.lastResult = {
      optimized_text: item.optimized_text,
      interview_text: item.interview_text,
    };
    wx.navigateTo({ url: "/pages/result/result?id=" + item.id });
  },
});
