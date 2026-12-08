const app = getApp();
const config = require("../config");

/**
 * 统一请求头：开发模式带 mock 用户，正式环境带 JWT。
 * 开发模式下后端完全关闭 JWT 通道，必须始终带 X-Mock-User-Id，
 * 否则登录拿到 token 后改用 Authorization 会被 401。
 */
function authHeaders(extra = {}) {
  if (config.isDev) {
    return { "X-Mock-User-Id": app.globalData.mockUserId || "dev-user", ...extra };
  }
  return { Authorization: `Bearer ${app.globalData.token}`, ...extra };
}

/** 401 时清掉失效 token 并重新登录一次；仍失败则交给调用方处理。 */
function withReauth(doRequest) {
  return new Promise((resolve, reject) => {
    const attempt = (retried) => {
      doRequest()
        .then(resolve)
        .catch(async (err) => {
          if (err && err.statusCode === 401 && !retried) {
            app.clearToken();
            try {
              await app.ensureLogin(true);
              attempt(true);
              return;
            } catch (e) {
              reject(err);
              return;
            }
          }
          reject(err);
        });
    };
    attempt(false);
  });
}

function request(path, { method = "GET", data = {} } = {}) {
  return withReauth(
    () =>
      new Promise((resolve, reject) => {
        wx.request({
          url: app.globalData.apiBase + path,
          method,
          data,
          header: authHeaders(),
          success(res) {
            if (res.statusCode >= 200 && res.statusCode < 300) {
              resolve(res.data);
            } else {
              const err = (res.data && res.data.detail) || `请求失败 ${res.statusCode}`;
              if (res.statusCode !== 429 && res.statusCode !== 401) {
                wx.showToast({ title: err, icon: "none" });
              }
              reject({ statusCode: res.statusCode, detail: err });
            }
          },
          fail(err) {
            wx.showToast({ title: "网络错误，请检查后端是否启动", icon: "none" });
            reject(err);
          },
        });
      })
  );
}

function uploadPdf(filePath) {
  return withReauth(
    () =>
      new Promise((resolve, reject) => {
        wx.uploadFile({
          url: app.globalData.apiBase + "/api/parse-pdf",
          filePath: filePath,
          name: "file",
          header: authHeaders(),
          success(res) {
            try {
              const data = JSON.parse(res.data);
              if (res.statusCode >= 200 && res.statusCode < 300) {
                resolve(data);
              } else {
                if (res.statusCode !== 401) {
                  wx.showToast({
                    title: data.detail || "解析失败",
                    icon: "none",
                  });
                }
                reject({ statusCode: res.statusCode, detail: data.detail });
              }
            } catch (e) {
              wx.showToast({ title: "解析返回格式错误", icon: "none" });
              reject(e);
            }
          },
          fail(err) {
            wx.showToast({ title: "上传失败，请检查后端", icon: "none" });
            reject(err);
          },
        });
      })
  );
}

function uploadDocx(filePath) {
  return withReauth(
    () =>
      new Promise((resolve, reject) => {
        wx.uploadFile({
          url: app.globalData.apiBase + "/api/parse-docx",
          filePath,
          name: "file",
          header: authHeaders(),
          success(res) {
            try {
              const data = JSON.parse(res.data);
              if (res.statusCode >= 200 && res.statusCode < 300) {
                resolve(data);
              } else {
                if (res.statusCode !== 401) {
                  wx.showToast({ title: data.detail || "解析失败", icon: "none" });
                }
                reject({ statusCode: res.statusCode, detail: data.detail });
              }
            } catch (e) {
              wx.showToast({ title: "解析返回格式错误", icon: "none" });
              reject(e);
            }
          },
          fail(err) {
            wx.showToast({ title: "上传失败，请检查后端", icon: "none" });
            reject(err);
          },
        });
      })
  );
}

/** 保格式改写：上传原始 Word，返回改写后的 Word（base64）与配套文案 */
function rewriteDocx(filePath, jdText, jobType) {
  return withReauth(
    () =>
      new Promise((resolve, reject) => {
        wx.uploadFile({
          url: app.globalData.apiBase + "/api/rewrite-docx",
          filePath,
          name: "file",
          formData: { jd_text: jdText, job_type: jobType || "其他" },
          header: authHeaders(),
          success(res) {
            try {
              const data = JSON.parse(res.data);
              if (res.statusCode >= 200 && res.statusCode < 300) {
                resolve(data);
              } else {
                if (res.statusCode !== 401 && res.statusCode !== 429) {
                  wx.showToast({ title: data.detail || "改写失败", icon: "none" });
                }
                reject({ statusCode: res.statusCode, detail: data.detail });
              }
            } catch (e) {
              reject(e);
            }
          },
          fail: reject,
        });
      })
  );
}

function exportPdf(text) {
  return withReauth(
    () =>
      new Promise((resolve, reject) => {
        wx.request({
          url: app.globalData.apiBase + "/api/export-pdf",
          method: "POST",
          data: { text },
          header: authHeaders({ "Content-Type": "application/json" }),
          responseType: "arraybuffer",
          success(res) {
            if (res.statusCode >= 200 && res.statusCode < 300) {
              resolve(res.data);
            } else {
              reject({ statusCode: res.statusCode, detail: "PDF 导出失败" });
            }
          },
          fail: reject,
        });
      })
  );
}

/** 把改写后的 Word 转成保留原排版的 PDF，返回 base64。 */
function exportDocxPdf(filePath) {
  return withReauth(
    () =>
      new Promise((resolve, reject) => {
        wx.uploadFile({
          url: app.globalData.apiBase + "/api/export-docx-pdf",
          filePath,
          name: "file",
          header: authHeaders(),
          success(res) {
            try {
              const data = JSON.parse(res.data);
              if (res.statusCode >= 200 && res.statusCode < 300) {
                resolve(data.pdf_base64);
              } else {
                reject({
                  statusCode: res.statusCode,
                  detail: data.detail || "PDF 导出失败",
                });
              }
            } catch (e) {
              reject(e);
            }
          },
          fail: reject,
        });
      })
  );
}

function decodeChunk(arrayBuffer) {
  if (typeof TextDecoder !== "undefined") {
    return new TextDecoder("utf-8").decode(arrayBuffer);
  }
  return wx.arrayBufferToString(arrayBuffer);
}

// 从缓冲区里切出完整的 SSE 事件块，返回 { events, rest }
function drainEvents(buffer) {
  const events = [];
  let rest = buffer;
  let idx = rest.indexOf("\n\n");
  while (idx !== -1) {
    const block = rest.slice(0, idx);
    rest = rest.slice(idx + 2);
    const dataLine = block
      .split("\n")
      .find((line) => line.startsWith("data: "));
    if (dataLine) {
      try {
        events.push(JSON.parse(dataLine.slice(6)));
      } catch (e) {
        // 解析失败的块直接忽略，不影响后续事件
      }
    }
    idx = rest.indexOf("\n\n");
  }
  return { events, rest };
}

/**
 * 流式生成：实时拿到节点进度与校验结论。
 * 小程序没有 EventSource，用 wx.request 的 enableChunked 自己解析 SSE。
 */
function generateStream(payload, { onEvent } = {}) {
  return new Promise((resolve, reject) => {
    let buffer = "";
    let settled = false;

    const handle = (event) => {
      if (event.event === "done") {
        settled = true;
        resolve(event);
        return true;
      }
      if (event.event === "error") {
        settled = true;
        reject({ statusCode: 500, detail: event.detail || "生成失败" });
        return true;
      }
      if (onEvent) onEvent(event);
      return false;
    };

    const task = wx.request({
      url: app.globalData.apiBase + "/api/generate/stream",
      method: "POST",
      data: payload,
      enableChunked: true,
      header: authHeaders({ "Content-Type": "application/json" }),
      success(res) {
        if (settled) return;
        if (res.statusCode < 200 || res.statusCode >= 300) {
          settled = true;
          let detail = `请求失败 ${res.statusCode}`;
          try {
            const body = typeof res.data === "string" ? JSON.parse(res.data) : res.data;
            detail = (body && body.detail) || detail;
          } catch (e) {}
          reject({ statusCode: res.statusCode, detail });
          return;
        }
        // 兜底：个别基础库不触发 onChunkReceived，完整响应在这里到达
        if (typeof res.data === "string") {
          buffer += res.data;
          const { events } = drainEvents(buffer);
          events.forEach(handle);
        }
        if (!settled) {
          settled = true;
          reject({ statusCode: 0, detail: "流式响应中断" });
        }
      },
      fail(err) {
        if (settled) return;
        settled = true;
        reject({ statusCode: 0, detail: "网络错误", raw: err });
      },
    });

    if (task && typeof task.onChunkReceived === "function") {
      task.onChunkReceived((res) => {
        if (settled) return;
        buffer += decodeChunk(res.data);
        const { events, rest } = drainEvents(buffer);
        buffer = rest;
        for (const event of events) {
          if (handle(event)) break;
        }
      });
    }
  });
}

module.exports = {
  generate: (payload) => request("/api/generate", { method: "POST", data: payload }),
  generateStream,
  history: () => request("/api/history"),
  deleteHistory: (id) => request("/api/history/" + id, { method: "DELETE" }),
  uploadPdf,
  uploadDocx,
  rewriteDocx,
  exportPdf,
  exportDocxPdf,
  agreePrivacy: () => request("/auth/privacy-consent", { method: "POST" }),
  exportData: () => request("/api/privacy/export"),
  deleteAccount: () => request("/api/privacy/account", { method: "DELETE" }),
};
