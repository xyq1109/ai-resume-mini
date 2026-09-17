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

  longPressItem(e) {
    const item = e.currentTarget.dataset.item;
    wx.showActionSheet({
      itemList: ["删除这条记录"],
      itemColor: "#e64340",
      success: async (res) => {
        if (res.tapIndex === 0) {
          try {
            await api.deleteHistory(item.id);
            wx.showToast({ title: "已删除", icon: "success" });
            this.load();
          } catch (e) {
            wx.showToast({ title: "删除失败", icon: "none" });
          }
        }
      },
    });
  },
});
