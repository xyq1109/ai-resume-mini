Page({
  data: {
    remaining: 3,
  },
  onShow() {
    this.setData({ remaining: getApp().globalData.remainingToday });
  },
});
