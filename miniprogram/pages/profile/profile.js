const api = require("../../utils/api");

Page({
  data: {
    remaining: 3,
  },

  onShow() {
    this.setData({ remaining: getApp().globalData.remainingToday });
  },

  openPolicy() {
    wx.navigateTo({ url: "/pages/privacy/privacy" });
  },

  async exportData() {
    wx.showLoading({ title: "正在导出...", mask: true });
    try {
      const data = await api.exportData();
      wx.hideLoading();
      // 小程序无法直接下载文件，改为复制到剪贴板供用户自行保存
      wx.setClipboardData({
        data: JSON.stringify(data, null, 2),
        success: () => {
          wx.showModal({
            title: "导出完成",
            content: "你的全部数据已复制到剪贴板，可粘贴到备忘录或文档中保存。",
            showCancel: false,
          });
        },
      });
    } catch (e) {
      wx.hideLoading();
      wx.showToast({ title: "导出失败，请稍后重试", icon: "none" });
    }
  },

  deleteAccount() {
    wx.showModal({
      title: "确认注销账号？",
      content: "注销后你的全部简历、生成记录与执行轨迹都会被永久删除，无法恢复。",
      confirmText: "确认注销",
      confirmColor: "#e64340",
      success: async (res) => {
        if (!res.confirm) return;
        wx.showLoading({ title: "正在删除...", mask: true });
        try {
          await api.deleteAccount();
          wx.hideLoading();
          getApp().clearToken();
          wx.removeStorageSync("form_draft");
          wx.showModal({
            title: "已注销",
            content: "你的账号与全部数据已删除。",
            showCancel: false,
            success: () => {
              getApp().ensureLogin(true).catch(() => {});
              wx.reLaunch({ url: "/pages/index/index" });
            },
          });
        } catch (e) {
          wx.hideLoading();
          wx.showToast({ title: "注销失败，请稍后重试", icon: "none" });
        }
      },
    });
  },
});
