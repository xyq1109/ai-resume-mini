const api = require("../../utils/api");

const STORAGE_KEY = "form_draft";

Page({
  data: {
    jd: "",
    resume: "",
    loading: false,
    progressText: "",
    jobTypes: ["技术岗", "产品岗", "运营岗", "设计岗", "其他"],
    jobTypeIndex: 0,
  },

  onLoad() {
    const draft = wx.getStorageSync(STORAGE_KEY);
    if (draft) {
      this.setData({
        jd: draft.jd || "",
        resume: draft.resume || "",
      });
    }
  },

  onJdInput(e) {
    this.setData({ jd: e.detail.value });
    this.saveDraft();
  },

  onResumeInput(e) {
    this.setData({ resume: e.detail.value });
    this.saveDraft();
  },

  onJobTypeChange(e) {
    this.setData({ jobTypeIndex: e.detail.value });
  },

  saveDraft() {
    const { jd, resume } = this.data;
    wx.setStorageSync(STORAGE_KEY, { jd, resume });
  },

  choosePdf() {
    wx.chooseMessageFile({
      count: 1,
      type: "file",
      extension: ["pdf"],
      success: (res) => {
        const filePath = res.tempFiles[0].path;
        wx.showLoading({ title: "正在识别 PDF...", mask: true });
        api.uploadPdf(filePath)
          .then((data) => {
            wx.hideLoading();
            this.setData({ resume: data.text });
            this.saveDraft();
            wx.showToast({ title: "识别成功", icon: "success" });
          })
          .catch(() => {
            wx.hideLoading();
          });
      },
    });
  },

  async submit() {
    const { jd, resume, loading } = this.data;
    if (loading) return;
    if (!jd.trim() || !resume.trim()) {
      wx.showToast({ title: "请把两段内容都填上", icon: "none" });
      return;
    }

    this.setData({ loading: true });

    const steps = [
      "正在分析岗位要求...",
      "正在匹配你的简历经历...",
      "正在生成优化后的段落...",
      "正在撰写面试自我介绍...",
    ];
    let stepIdx = 0;
    this.setData({ progressText: steps[0] });
    this._timer = setInterval(() => {
      stepIdx = Math.min(stepIdx + 1, steps.length - 1);
      this.setData({ progressText: steps[stepIdx] });
    }, 8000);

    try {
      const result = await api.generate({
        jd_text: jd,
        resume_text: resume,
        job_type: this.data.jobTypes[this.data.jobTypeIndex],
      });
      clearInterval(this._timer);
      this.setData({ loading: false });

      wx.removeStorageSync(STORAGE_KEY);

      getApp().globalData.lastResult = result;
      getApp().globalData.remainingToday = result.remaining_today;

      wx.navigateTo({
        url: `/pages/result/result?id=${result.id}`,
      });
    } catch (e) {
      clearInterval(this._timer);
      this.setData({ loading: false });

      if (e.statusCode === 429) {
        wx.showModal({
          title: "今日次数已用完",
          content: "每天免费 3 次，明天再来吧。分享给好友可以让更多人用上～",
          showCancel: false,
          confirmText: "知道了",
        });
      }
    }
  },
});
