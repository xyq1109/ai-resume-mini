Page({
  data: {
    remaining: 3,
  },
  onShow() {
    this.setData({ remaining: getApp().globalData.remainingToday });
  },
  goForm() {
    if (this.data.remaining <= 0) {
      wx.showModal({
        title: "今日次数已用完",
        content: "每天免费 3 次，明天再来吧。分享给好友可以让更多人用上～",
        showCancel: false,
        confirmText: "知道了",
      });
      return;
    }
    wx.navigateTo({ url: "/pages/form/form" });
  },
  tryDemo() {
    const demoJd = "招聘后端开发工程师，要求熟悉 Python、FastAPI、MySQL，有 RESTful API 开发经验，了解 Linux 部署。";
    const demoResume = "张三，3年Python开发经验，做过Flask项目，写过数据库查询，熟悉Linux，会用SQLAlchemy。";
    wx.setStorageSync("form_draft", { jd: demoJd, resume: demoResume });
    wx.navigateTo({ url: "/pages/form/form" });
  },
});
