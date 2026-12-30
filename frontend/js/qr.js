/**
 * Client-side QR Sticker generation (Canvas -> Printable / PNG)
 * and html5-qrcode webcam + local image file decoding.
 */

export function drawQrStickerCanvas(canvas, token, title = "", branchCode = "") {
  const ctx = canvas.getContext("2d");
  const width = 320;
  const height = 390;
  canvas.width = width;
  canvas.height = height;

  ctx.fillStyle = "#ffffff";
  ctx.fillRect(0, 0, width, height);

  ctx.strokeStyle = "#14365d";
  ctx.lineWidth = 3;
  ctx.strokeRect(8, 8, width - 16, height - 16);

  ctx.fillStyle = "#14365d";
  ctx.font = "bold 15px Segoe UI, sans-serif";
  ctx.textAlign = "center";
  ctx.fillText("VIDYASETU MAIN LIBRARY", width / 2, 34);

  if (typeof window.qrcode !== "function") {
    ctx.fillStyle = "#b91c1c";
    ctx.font = "13px Segoe UI, sans-serif";
    ctx.fillText("QR library offline; use token below:", width / 2, 160);
  } else {
    const qr = window.qrcode(0, "M");
    qr.addData(token);
    qr.make();

    const count = qr.getModuleCount();
    const qrArea = 220;
    const cell = Math.floor(qrArea / count);
    const actualSize = cell * count;
    const offsetX = Math.floor((width - actualSize) / 2);
    const offsetY = 52;

    ctx.fillStyle = "#ffffff";
    ctx.fillRect(offsetX - 8, offsetY - 8, actualSize + 16, actualSize + 16);

    ctx.fillStyle = "#0f172a";
    for (let r = 0; r < count; r += 1) {
      for (let c = 0; c < count; c += 1) {
        if (qr.isDark(r, c)) {
          ctx.fillRect(offsetX + c * cell, offsetY + r * cell, cell, cell);
        }
      }
    }
  }

  ctx.fillStyle = "#0f172a";
  ctx.font = "bold 18px Consolas, monospace";
  ctx.fillText(token, width / 2, 305);

  ctx.fillStyle = "#475569";
  ctx.font = "12px Segoe UI, sans-serif";
  const shortTitle = title.length > 36 ? `${title.slice(0, 33)}...` : title;
  ctx.fillText(shortTitle, width / 2, 332);

  if (branchCode) {
    ctx.fillStyle = "#0f766e";
    ctx.font = "bold 12px Segoe UI, sans-serif";
    ctx.fillText(`Class / Branch: ${branchCode}`, width / 2, 358);
  }
}

export function downloadCanvasPng(canvas, filename) {
  const link = document.createElement("a");
  link.download = filename;
  link.href = canvas.toDataURL("image/png");
  link.click();
}

export class QrDeskScanner {
  constructor() {
    this.scanner = null;
    this.isRunning = false;
  }

  async startCamera(containerId, onDecoded, onError) {
    if (typeof window.Html5Qrcode !== "function") {
      onError("html5-qrcode script is unavailable (check internet or enter token manually).");
      return;
    }
    if (this.isRunning) return;

    this.scanner = new window.Html5Qrcode(containerId);
    try {
      await this.scanner.start(
        { facingMode: "environment" },
        { fps: 10, qrbox: { width: 220, height: 220 } },
        (decodedText) => {
          onDecoded(decodedText.trim());
        },
        () => {}
      );
      this.isRunning = true;
    } catch (err) {
      this.scanner = null;
      this.isRunning = false;
      onError(`Webcam could not start: ${err.message || err}`);
    }
  }

  async stopCamera() {
    if (!this.scanner || !this.isRunning) return;
    try {
      await this.scanner.stop();
      await this.scanner.clear();
    } catch {
      // Ignore cleanup errors
    } finally {
      this.scanner = null;
      this.isRunning = false;
    }
  }

  async scanImageFile(file, containerId, onDecoded, onError) {
    if (typeof window.Html5Qrcode !== "function") {
      onError("html5-qrcode script is unavailable (check internet or enter token manually).");
      return;
    }
    await this.stopCamera();
    const fileScanner = new window.Html5Qrcode(containerId);
    try {
      const decodedText = await fileScanner.scanFile(file, false);
      onDecoded(decodedText.trim());
    } catch (err) {
      onError(`Could not decode a QR token from that image: ${err.message || err}`);
    } finally {
      try {
        fileScanner.clear();
      } catch {
        // Ignore
      }
    }
  }
}
