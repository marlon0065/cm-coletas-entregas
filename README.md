# CM Coletas e Entregas - Versão Completa (Render-ready)

Conteúdo: Flask app (templates), Google Maps (Places autocomplete), notificações WhatsApp via Twilio (opcional), SQLite por padrão.

Admin padrão:
- Email: admin@cmcoletas.com
- Senha: admin123

Variáveis de ambiente importantes (.env):
- FLASK_ENV=production
- SECRET_KEY=uma_chave_secreta
- DATABASE_URL=sqlite:///delivery.db
- ADMIN_EMAIL=admin@cmcoletas.com
- ADMIN_PASSWORD=admin123
- SITE_NAME=CM Coletas e Entregas
- GOOGLE_MAPS_API_KEY=YOUR_GOOGLE_MAPS_JS_API_KEY
- TWILIO_ACCOUNT_SID=
- TWILIO_AUTH_TOKEN=
- TWILIO_WHATSAPP_FROM=whatsapp:+1415...
- ADMIN_WHATSAPP_LIST=whatsapp:+55... , whatsapp:+55...  # números separados por vírgula
