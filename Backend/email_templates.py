"""Transactional email content for SmartMaint AI."""
from html import escape


def welcome_email(full_name: str, frontend_origin: str) -> tuple[str, str]:
    dashboard_url = f'{frontend_origin.rstrip("/")}/dashboard'
    text = (
        f'Hello {full_name},\n\n'
        'Welcome to SmartMaint AI. Your email has been verified and your account is ready.\n\n'
        'Your workspace brings machine health and maintenance into a clearer view. '
        'You can explore the dashboard and available modules as they are introduced.\n\n'
        f'Open your dashboard: {dashboard_url}\n\n'
        'Thank you for joining us,\nThe SmartMaint AI team\n\n'
        'This email was sent because an account was created using this address.'
    )
    name = escape(full_name)
    url = escape(dashboard_url, quote=True)
    html = f'''<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Welcome to SmartMaint AI</title></head>
<body style="margin:0;padding:0;background-color:#f3f6f8;color:#173149;font-family:Arial,Helvetica,sans-serif;">
<div style="display:none;font-size:1px;color:#f3f6f8;line-height:1px;max-height:0;overflow:hidden;">Your account is verified. Welcome to a clearer view of maintenance.</div>
<table role="presentation" width="100%" cellspacing="0" cellpadding="0" style="background-color:#f3f6f8;"><tr><td align="center" style="padding:36px 16px;">
<table role="presentation" width="100%" cellspacing="0" cellpadding="0" style="max-width:600px;background-color:#ffffff;border:1px solid #e2eaee;border-radius:10px;">
<tr><td style="background-color:#102d48;padding:28px 36px;border-radius:9px 9px 0 0;"><span style="font-size:21px;font-weight:bold;letter-spacing:-0.6px;color:#ffffff;">SmartMaint <span style="color:#8ed2cc;">AI</span></span><br><span style="font-size:10px;letter-spacing:1.7px;color:#a7c4cf;">INTELLIGENT MAINTENANCE</span></td></tr>
<tr><td style="padding:38px 36px 32px;"><span style="font-size:11px;font-weight:bold;letter-spacing:1.5px;color:#348c94;">YOUR ACCOUNT IS VERIFIED</span>
<h1 style="font-size:30px;line-height:1.2;letter-spacing:-0.8px;color:#102d48;margin:14px 0 22px;">Welcome to SmartMaint AI.</h1>
<p style="font-size:16px;line-height:1.7;margin:0 0 15px;color:#334e62;">Hello {name},</p>
<p style="font-size:16px;line-height:1.7;margin:0 0 15px;color:#536b7d;">Your email has been verified and your account is ready. We're glad to have you with us.</p>
<p style="font-size:16px;line-height:1.7;margin:0 0 26px;color:#536b7d;">Your workspace brings machine health and maintenance into a clearer view. Explore the dashboard and available modules as they are introduced.</p>
<table role="presentation" cellspacing="0" cellpadding="0"><tr><td style="border-radius:6px;background-color:#123650;"><a href="{url}" style="display:inline-block;padding:14px 22px;font-size:14px;font-weight:bold;text-decoration:none;color:#ffffff;">Open your dashboard</a></td></tr></table>
<p style="font-size:14px;line-height:1.6;margin:30px 0 0;color:#536b7d;">Thank you for joining us,<br><strong style="color:#173149;">The SmartMaint AI team</strong></p></td></tr>
<tr><td style="padding:22px 36px;border-top:1px solid #e9eff2;background-color:#fafcfc;border-radius:0 0 9px 9px;"><p style="font-size:12px;line-height:1.6;color:#8295a2;margin:0;">This email was sent because an account was created using this address.</p></td></tr>
</table></td></tr></table></body></html>'''
    return text, html


def employee_welcome_email(full_name: str, organization: str, role: str, frontend_origin: str) -> tuple[str, str]:
    """Welcome a member after their organization invitation has been accepted."""
    role_name = {'admin': 'Admin', 'manager': 'Maintenance Manager', 'technician': 'Technician', 'viewer': 'Viewer'}.get(role, role)
    login_url = f'{frontend_origin.rstrip("/")}/login'
    text = (f'Hello {full_name},\n\nWelcome to SmartMaint AI. Your invitation has been accepted and your role is {role_name}.\n\n'
            f'Sign in and select {role_name} to access the workspace: {login_url}\n\n'
            'If you do not recognize this organization, contact its administrator.\n\n'
            'Kind regards,\nThe SmartMaint AI team')
    name, display_role = escape(full_name), escape(role_name)
    url = escape(login_url, quote=True)
    html = f'''<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Welcome to SmartMaint AI</title></head>
<body style="margin:0;padding:0;background:#f3f6f8;color:#173149;font-family:Arial,Helvetica,sans-serif;">
<table role="presentation" width="100%" cellspacing="0" cellpadding="0"><tr><td align="center" style="padding:36px 16px;">
<table role="presentation" width="100%" cellspacing="0" cellpadding="0" style="max-width:600px;background:#fff;border:1px solid #e2eaee;border-radius:10px;">
<tr><td style="background:#102d48;padding:28px 36px;color:#fff;font-size:21px;font-weight:bold;">SmartMaint <span style="color:#8ed2cc;">AI</span></td></tr>
<tr><td style="padding:36px;"><span style="font-size:11px;letter-spacing:1.5px;color:#348c94;font-weight:bold;">YOUR INVITATION HAS BEEN ACCEPTED</span>
<h1 style="font-size:28px;line-height:1.25;color:#102d48;margin:16px 0 22px;">Welcome to SmartMaint AI.</h1>
<p style="font-size:16px;line-height:1.6;">Hello {name},</p><p style="font-size:16px;line-height:1.7;color:#536b7d;">Your invitation has been accepted. Your SmartMaint AI workspace is ready.</p>
<table role="presentation" width="100%" cellspacing="0" cellpadding="0" style="background:#f2f8f7;border:1px solid #e1eeeb;"><tr><td style="padding:16px;font-size:14px;line-height:1.7;">Software: <strong>SmartMaint AI</strong><br>Role: <strong>{display_role}</strong></td></tr></table>
<p style="font-size:15px;line-height:1.7;color:#536b7d;">To access the workspace, sign in and select <strong>{display_role}</strong> as your role.</p>
<table role="presentation" cellspacing="0" cellpadding="0"><tr><td style="background:#123650;border-radius:6px;"><a href="{url}" style="display:inline-block;padding:14px 22px;font-size:14px;font-weight:bold;text-decoration:none;color:#fff;">Sign in to SmartMaint AI</a></td></tr></table>
<p style="font-size:14px;line-height:1.6;color:#536b7d;margin:28px 0 0;">If you do not recognize this organization, contact its administrator.</p><p style="font-size:14px;line-height:1.6;color:#536b7d;">Kind regards,<br><strong>The SmartMaint AI team</strong></p></td></tr>
</table></td></tr></table></body></html>'''
    return text, html
