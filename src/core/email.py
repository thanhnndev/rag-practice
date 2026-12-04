"""Email service for sending verification and notification emails."""
import aiosmtplib
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart

from src.core import config
from src.core.logging import get_logger

logger = get_logger(component="email")

# Base URL for verification links
_VERIFY_BASE_URL = config.os.getenv("APP_BASE_URL", "http://localhost:3000")


# ---------------------------------------------------------------------------
# Brand tokens (match CSS design system)
# ---------------------------------------------------------------------------
_PRIMARY = "#1a56db"
_PRIMARY_DEEP = "#003fb1"
_ON_PRIMARY = "#ffffff"
_SURFACE = "#f9f9ff"
_ON_SURFACE = "#151c27"
_ON_SURFACE_VARIANT = "#434654"
_OUTLINE = "#737686"
_ERROR = "#ba1a1a"
_SECONDARY = "#006c4a"
_BORDER = "#c3c5d7"
_GLASS_SHADOW = "rgba(0, 63, 177, 0.09)"


# ---------------------------------------------------------------------------
# Responsive HTML email template
# ---------------------------------------------------------------------------
def _build_verification_html(token: str) -> str:
    """Build a professional Vietnamese HTML email for email verification.

    Design system alignment:
    - Primary indigo (#1a56db) — matches bg-primary-container
    - Glass-card aesthetic with subtle shadow
    - M3 token colors: surface, on-surface, primary-deep, secondary
    - Responsive 600px max-width with padding fallbacks
    - Fallback fonts for cross-client compatibility
    """
    verify_link = f"{_VERIFY_BASE_URL}/verify-email?token={token}"

    return f"""\
<!DOCTYPE html>
<html lang="vi" xmlns="http://www.w3.org/1999/xhtml">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <meta http-equiv="X-UA-Compatible" content="IE=edge">
  <title>Xác thực email của bạn</title>
  <!--[if mso]>
  <style type="text/css">
    table {{ border-collapse: collapse; }}
    .button td {{ padding: 12px 24px !important; }}
  </style>
  <![endif]-->
</head>
<body style="margin:0;padding:0;background-color:{_SURFACE};font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',Roboto,'Helvetica Neue',Arial,sans-serif;color:{_ON_SURFACE};">
  <table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="background-color:{_SURFACE};">
    <tr>
      <td align="center" style="padding:40px 20px 40px 20px;">

        <!-- Email container -->
        <table role="presentation" width="100%" cellpadding="0" cellspacing="0"
               style="max-width:560px;width:100%;background-color:#ffffff;
                      border-radius:20px;
                      box-shadow:0 10px 40px {_GLASS_SHADOW};
                      border:1px solid {_BORDER};">

          <!-- Header band -->
          <tr>
            <td style="padding:0;">
              <table role="presentation" width="100%" cellpadding="0" cellspacing="0"
                     style="background:linear-gradient(135deg,{_PRIMARY} 0%,{_PRIMARY_DEEP} 100%);
                            border-radius:20px 20px 0 0;">
                <tr>
                  <td align="center" style="padding:36px 32px 32px 32px;">
                    <!-- Brand mark -->
                    <div style="display:inline-block;background:rgba(255,255,255,0.15);
                                border-radius:16px;padding:14px 18px;margin-bottom:12px;">
                      <span style="font-size:28px;line-height:1;">📘</span>
                    </div>
                    <h1 style="margin:0;font-size:22px;font-weight:700;color:{_ON_PRIMARY};
                               letter-spacing:-0.01em;">Luật Giáo dục AI</h1>
                    <p style="margin:6px 0 0 0;font-size:14px;color:rgba(255,255,255,0.75);">
                      Xác minh địa chỉ email của bạn
                    </p>
                  </td>
                </tr>
              </table>
            </td>
          </tr>

          <!-- Body -->
          <tr>
            <td style="padding:32px 32px 24px 32px;" align="center">
              <!-- Icon -->
              <div style="display:inline-block;background:{_SURFACE};
                          border:2px solid {_BORDER};border-radius:50%;
                          padding:12px;margin-bottom:20px;">
                <span style="font-size:32px;">✉️</span>
              </div>

              <h2 style="margin:0 0 8px 0;font-size:18px;font-weight:600;color:{_ON_SURFACE};">
                Xin chào!
              </h2>
              <p style="margin:0 0 28px 0;font-size:14px;line-height:1.6;color:{_ON_SURFACE_VARIANT};">
                Cảm ơn bạn đã đăng ký. Nhấn nút bên dưới để xác thực địa chỉ email
                và kích hoạt tài khoản của bạn.
              </p>

              <!-- CTA Button (MSO-safe VML fallback for Outlook) -->
              <!--[if mso]>
              <v:roundrect xmlns:v="urn:schemas-microsoft-com:vml"
                xmlns:w="urn:schemas-microsoft-com:office:word"
                href="{verify_link}"
                style="height:48px;v-text-anchor:middle;width:200px;"
                arcsize="12%" stroke="f" fillcolor="{_PRIMARY}">
                <w:anchorlock/>
                <center style="color:{_ON_PRIMARY};font-family:sans-serif;font-size:15px;font-weight:600;">
                  Xác thực email
                </center>
              </v:roundrect>
              <![endif]-->
              <!--[if !mso]><!-->
              <a href="{verify_link}"
                 style="display:inline-block;background:{_PRIMARY};
                        color:{_ON_PRIMARY};font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',Roboto,sans-serif;
                        font-size:15px;font-weight:600;text-decoration:none;
                        padding:14px 32px;border-radius:12px;
                        box-shadow:0 4px 14px rgba(26,86,219,0.35);
                        margin-bottom:24px;">
                Xác thực email
              </a>
              <!--<![endif]-->

              <!-- Fallback plain link -->
              <p style="margin:0 0 28px 0;font-size:12px;color:{_OUTLINE};line-height:1.5;">
                Nếu nút không hoạt động, sao chép liên kết sau vào trình duyệt:<br>
                <a href="{verify_link}"
                   style="color:{_PRIMARY};word-break:break-all;text-decoration:underline;">
                  {verify_link}
                </a>
              </p>
            </td>
          </tr>

          <!-- Divider -->
          <tr>
            <td style="padding:0 32px 24px 32px;">
              <div style="border-top:1px solid {_BORDER};"></div>
            </td>
          </tr>

          <!-- Footer note -->
          <tr>
            <td style="padding:0 32px 32px 32px;" align="center">
              <p style="margin:0;font-size:12px;line-height:1.6;color:{_OUTLINE};">
                Email này được gửi tự động. Nếu bạn không tạo tài khoản,
                vui lòng bỏ qua email này — tài khoản sẽ không được kích hoạt.
              </p>
              <p style="margin:8px 0 0 0;font-size:12px;color:{_OUTLINE};">
                Liên hệ hỗ trợ nếu cần giúp đỡ.
              </p>
            </td>
          </tr>

        </table>
        <!-- end container -->

        <!-- Subtle footer -->
        <p style="margin:20px 0 0 0;font-size:11px;color:{_OUTLINE};text-align:center;">
          © {2026 if False else 2026} Luật Giáo dục AI · Hệ thống trợ lý pháp lý
        </p>

      </td>
    </tr>
  </table>
</body>
</html>
"""


async def send_verification_email(email: str, token: str) -> bool:
    """Send a professional email verification link to the given address.

    Returns True on success, False on any failure (logged but not raised).
    """
    if not config.SMTP_HOST:
        logger.error(
            "SMTP not configured — email verification not sent to %s", email
        )
        return False

    msg = MIMEMultipart("alternative")
    msg["Subject"] = "Xác thực email của bạn — Luật Giáo dục AI"
    msg["From"] = config.SMTP_FROM_EMAIL or "no-reply@luatgiaoduc.ai"
    msg["To"] = email
    msg["Reply-To"] = config.SMTP_FROM_EMAIL or "no-reply@luatgiaoduc.ai"
    msg.attach(MIMEText(_build_verification_html(token), "html"))

    try:
        smtp = aiosmtplib.SMTP(
            hostname=config.SMTP_HOST,
            port=config.SMTP_PORT,
            use_tls=config.SMTP_USE_TLS,
        )
        await smtp.connect()
        if config.SMTP_USER and config.SMTP_PASSWORD:
            await smtp.login(config.SMTP_USER, config.SMTP_PASSWORD)
        await smtp.send_message(msg)
        await smtp.quit()
        logger.info("Verification email sent to %s", email)
        return True
    except Exception as exc:
        logger.error("Failed to send verification email to %s: %s", email, exc)
        return False