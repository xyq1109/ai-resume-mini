const api = require("../../utils/api");
const fs = wx.getFileSystemManager();

Page({
  data: {
    optimized: "",
    interview: "",
    reviewNotes: "",
    remaining: 3,
    formattedDocxPath: "",
  },

  onLoad(options) {
    const r = getApp().globalData.lastResult;
    if (!r) {
      wx.showToast({ title: "没有结果，请重新生成", icon: "none" });
      setTimeout(() => wx.navigateBack(), 1500);
      return;
    }
    const formattedDocxPath = options && options.formatted
      ? getApp().globalData.formattedDocxPath || ""
      : "";
    this.setData({
      optimized: r.optimized_text || "",
      interview: r.interview_text || "",
      reviewNotes: r.review_notes || "",
      remaining: r.remaining_today,
      formattedDocxPath,
    });
    console.log("[result] onLoad options=", options, "formattedDocxPath=", formattedDocxPath);
  },

  openFormattedDocx() {
    const path = this.data.formattedDocxPath;
    console.log("[result] openFormattedDocx clicked", path);
    if (!path) {
      wx.showToast({ title: "简历文件未就绪，请重新生成", icon: "none" });
      return;
    }
    try {
      fs.accessSync(path);
    } catch (e) {
      wx.showToast({ title: "简历文件已失效，请重新生成", icon: "none" });
      return;
    }
    wx.showLoading({ title: "正在打开", mask: true });
    wx.openDocument({
      filePath: path,
      fileType: "docx",
      showMenu: true,
      success: () => wx.hideLoading(),
      fail: () => {
        wx.hideLoading();
        wx.showToast({ title: "打开失败，请重试", icon: "none" });
      },
    });
  },

  /** 从改写后的 Word 转 PDF，样式与 Word 一致，不是纯文本重排。 */
  async exportFormattedPdf() {
    const path = this.data.formattedDocxPath;
    console.log("[result] exportFormattedPdf clicked", path);
    if (!path) {
      wx.showToast({ title: "简历文件未就绪，请重新生成", icon: "none" });
      return;
    }
    try {
      fs.accessSync(path);
    } catch (e) {
      wx.showToast({ title: "简历文件已失效，请重新生成", icon: "none" });
      return;
    }
    wx.showLoading({ title: "正在生成 PDF", mask: true });
    let finished = false;
    const timer = setTimeout(() => {
      if (!finished) {
        wx.hideLoading();
        wx.showToast({ title: "转换较慢，请稍候重试", icon: "none" });
      }
    }, 15000);
    try {
      const base64 = await api.exportDocxPdf(path);
      const filePath = `${wx.env.USER_DATA_PATH}/resume-formatted.pdf`;
      fs.writeFile({
        filePath,
        data: wx.base64ToArrayBuffer(base64),
        success: () => {
          finished = true;
          clearTimeout(timer);
          wx.hideLoading();
          wx.openDocument({
            filePath,
            fileType: "pdf",
            showMenu: true,
            fail: () => wx.showToast({ title: "打开失败，请重试", icon: "none" }),
          });
        },
        fail: () => {
          finished = true;
          clearTimeout(timer);
          wx.hideLoading();
          wx.showToast({ title: "保存失败，请重试", icon: "none" });
        },
      });
    } catch (e) {
      finished = true;
      clearTimeout(timer);
      wx.hideLoading();
      wx.showToast({
        title: (e && e.detail) || "导出失败，请稍后重试",
        icon: "none",
      });
    }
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

  async exportPdf() {
    const text = this.data.optimized;
    if (!text) {
      wx.showToast({ title: "没有可导出的内容", icon: "none" });
      return;
    }
    wx.showLoading({ title: "正在生成 PDF", mask: true });
    try {
      const buffer = await api.exportPdf(text);
      const filePath = `${wx.env.USER_DATA_PATH}/optimized-resume.pdf`;
      fs.writeFile({
        filePath,
        data: buffer,
        success: () => {
          wx.hideLoading();
          wx.openDocument({
            filePath,
            fileType: "pdf",
            showMenu: true,
            fail: () => wx.showToast({ title: "打开失败，请重试", icon: "none" }),
          });
        },
        fail: () => {
          wx.hideLoading();
          wx.showToast({ title: "保存失败，请重试", icon: "none" });
        },
      });
    } catch (e) {
      wx.hideLoading();
      wx.showToast({ title: "导出失败，请稍后重试", icon: "none" });
    }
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
