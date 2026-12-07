const api = require("../../utils/api");

const STORAGE_KEY = "form_draft";
const CONSENT_KEY = "privacy_agreed";

Page({
  data: {
    jd: "",
    resume: "",
    loading: false,
    progressText: "",
    jobTypes: ["技术岗", "产品岗", "运营岗", "设计岗", "其他"],
    jobTypeIndex: 0,
    agreed: false,
  },

  onLoad() {
    const draft = wx.getStorageSync(STORAGE_KEY);
    if (draft) {
      this.setData({
        jd: draft.jd || "",
        resume: draft.resume || "",
      });
    }
    this.setData({ agreed: !!wx.getStorageSync(CONSENT_KEY) });
  },

  onConsentChange(e) {
    const agreed = (e.detail.value || []).includes("agreed");
    this.setData({ agreed });
    if (agreed) {
      wx.setStorageSync(CONSENT_KEY, true);
      // 留痕：把同意时刻记录到服务端
      api.agreePrivacy().catch(() => {});
    } else {
      wx.removeStorageSync(CONSENT_KEY);
    }
  },

  openPolicy() {
    wx.navigateTo({ url: "/pages/privacy/privacy" });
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
    const { jd, resume, loading, agreed } = this.data;
    if (loading) return;
    if (!jd.trim() || !resume.trim()) {
      wx.showToast({ title: "请把两段内容都填上", icon: "none" });
      return;
    }
    if (!agreed) {
      wx.showToast({ title: "请先阅读并同意隐私政策", icon: "none" });
      return;
    }

    this.setData({ loading: true, progressText: "正在提交..." });

    const payload = {
      jd_text: jd,
      resume_text: resume,
      job_type: this.data.jobTypes[this.data.jobTypeIndex],
    };

    // 真实进度：由后端节点事件驱动，不再用假计时器
    const onEvent = (event) => {
      if (event.event === "node" && event.phase === "start") {
        this.setData({ progressText: event.label + "..." });
      } else if (event.event === "verify") {
        this.setData({
          progressText: event.passed
            ? "校验通过，正在收尾..."
            : `发现 ${event.issues.length} 处问题，正在修复...`,
        });
      } else if (event.event === "repair") {
        this.setData({ progressText: `第 ${event.iteration} 轮修复...` });
      }
    };

    let result;
    try {
      result = await api.generateStream(payload, { onEvent });
    } catch (e) {
      if (e.statusCode === 429) {
        this.setData({ loading: false });
        this.showQuotaModal();
        return;
      }
      // 流式不可用时降级到同步接口，保证功能不中断
      this.setData({ progressText: "正在生成，请稍候..." });
      try {
        result = await api.generate(payload);
      } catch (err) {
        this.setData({ loading: false });
        if (err.statusCode === 429) {
          this.showQuotaModal();
        }
        return;
      }
    }

    this.setData({ loading: false });
    wx.removeStorageSync(STORAGE_KEY);

    getApp().globalData.lastResult = result;
    getApp().globalData.remainingToday = result.remaining_today;

    wx.navigateTo({
      url: `/pages/result/result?id=${result.id}`,
    });
  },

  showQuotaModal() {
    wx.showModal({
      title: "今日次数已用完",
      content: "每天免费 3 次，明天再来吧。分享给好友可以让更多人用上～",
      showCancel: false,
      confirmText: "知道了",
    });
  },
});
