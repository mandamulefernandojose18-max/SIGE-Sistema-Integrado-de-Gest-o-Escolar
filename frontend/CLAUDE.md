# frontend/ — Convenções SPA/PWA (SIGEIMA)

- Vanilla JS ES6+ modular em `js/`, páginas em `pages/`; Bootstrap 5.3.3, Bootstrap Icons, Chart.js 4.4.4. Sem frameworks pesados.
- Cadernetas/turmas: apenas por filtros em cascata (Classe → Secção/Área → Turma da Secção → Trimestre). Nunca listas abertas de botões ou chips; a altura da UI é constante para qualquer n.
- Sem dados fictícios: sem registos reais mostrar apenas o estado vazio explicativo.
- Mobile-first e responsivo; PWA instalável mas **exclusivamente online** (sem modo offline: o `service-worker.js` não guarda nada em cache nem intercepta a API); alterar `version.json` ao mudar assets.
- Tipografia de pautas/relatórios: Times New Roman; notas negativas a vermelho.
- Chamadas à API via `https://sigeima.duckdns.org/api/v1/`; nunca usar IPs.
- Respeitar o RBAC por departamento: cada painel só mostra o que o perfil pode ver.
