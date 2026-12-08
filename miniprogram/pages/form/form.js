const api = require("../../utils/api");
const fs = wx.getFileSystemManager();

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
    docxPath: "",       // 用户上传的 Word 原件路径，用于保格式改写
    docxName: "",
    sourceType: "",     // pdf / docx，用于提示用户哪种源格式能保留样式
  },

  onLoad() {
    const draft = wx.getStorageSync(STORAGE_KEY);
    if (draft) {
      // 临时文件可能已失效；失效时退回普通文本链路，而不是带着坏路径提交。
      let docxPath = draft.docxPath || "";
      if (docxPath) {
        try {
          fs.accessSync(docxPath);
        } catch (e) {
          docxPath = "";
        }
      }
      this.setData({
        jd: draft.jd || "",
        resume: draft.resume || "",
        docxPath,
        docxName: docxPath ? draft.docxName || "" : "",
        sourceType: docxPath ? draft.sourceType || "" : "",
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
    // 用户手动编辑文字后，原 Word 与文本不再一致，保格式链路失效
    this.setData({ resume: e.detail.value, docxPath: "", docxName: "", sourceType: "" });
    this.saveDraft();
  },

  onJobTypeChange(e) {
    this.setData({ jobTypeIndex: e.detail.value });
  },

  saveDraft() {
    const { jd, resume, docxPath, docxName, sourceType } = this.data;
    wx.setStorageSync(STORAGE_KEY, { jd, resume, docxPath, docxName, sourceType });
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
            this.setData({ resume: data.text, docxPath: "", docxName: "", sourceType: "pdf" });
            this.saveDraft();
            wx.showToast({ title: "识别成功", icon: "success" });
          })
          .catch((e) => {
            wx.hideLoading();
            wx.showToast({
              title: (e && e.detail) || "识别失败，请重试",
              icon: "none",
              duration: 2500,
            });
          });
      },
      fail: () => wx.showToast({ title: "文件选择失败，请重试", icon: "none" }),
    });
  },

  chooseDocx() {
    wx.chooseMessageFile({
      count: 1,
      type: "file",
      extension: ["docx"],
      success: (res) => {
        const file = res.tempFiles[0];
        wx.showLoading({ title: "正在识别 Word...", mask: true });
        api.uploadDocx(file.path)
          .then((data) => {
            wx.hideLoading();
            // 记录原件：提交时直接上传它改文字，才能保留原有排版
            this.setData({
              resume: data.text,
              docxPath: file.path,
              docxName: file.name || "",
              sourceType: "docx",
            });
            this.saveDraft();
            wx.showToast({ title: "已识别，可保留原格式", icon: "success" });
          })
          .catch((e) => {
            wx.hideLoading();
            wx.showToast({
              title: (e && e.detail) || "识别失败，请重试",
              icon: "none",
              duration: 2500,
            });
          });
      },
      fail: () => wx.showToast({ title: "文件选择失败，请重试", icon: "none" }),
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

    const jobType = this.data.jobTypes[this.data.jobTypeIndex];

    // Word 原件还在且文字没被手动改过 → 走保格式链路，只改文字不动排版
    if (this.data.docxPath) {
      return this.submitDocx(jd, jobType);
    }

    const payload = {
      jd_text: jd,
      resume_text: resume,
      job_type: jobType,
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

  async submitDocx(jd, jobType) {
    this.setData({ progressText: "正在保留原格式改写..." });
    try {
      const result = await api.rewriteDocx(this.data.docxPath, jd, jobType);

      // base64 → 本地文件，交给微信内置文档预览打开
      const fs = wx.getFileSystemManager();
      const filePath = `${wx.env.USER_DATA_PATH}/resume-formatted-${Date.now()}.docx`;
      fs.writeFileSync(filePath, wx.base64ToArrayBuffer(result.docx_base64));

      this.setData({ loading: false });
      wx.removeStorageSync(STORAGE_KEY);
      getApp().globalData.lastResult = {
        id: result.id,
        optimized_text: result.optimized_text || "",
        interview_text: result.interview_text,
        review_notes: result.review_notes,
        remaining_today: result.remaining_today,
      };
      getApp().globalData.remainingToday = result.remaining_today;
      getApp().globalData.formattedDocxPath = filePath;

      wx.navigateTo({
        url: `/pages/result/result?id=${result.id}&formatted=1`,
      });
    } catch (e) {
      this.setData({ loading: false });
      if (e && e.statusCode === 429) {
        this.showQuotaModal();
      }
    }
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
