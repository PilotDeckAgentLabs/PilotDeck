# PilotDeck Documentation

Welcome to PilotDeck documentation! This index helps you quickly find the right documentation for your needs.

---

## 🎯 Choose Your Path

### 👨‍💻 I'm a Developer Starting a New Session
**Start Here**: [ARCHITECTURE.md](./ARCHITECTURE.md)  
Quick overview of the entire codebase, technology stack, and design decisions.

### 🎨 I'm Working on the Frontend
**Start Here**: [frontend/docs/README.md](../frontend/docs/README.md)  
Vue 3 component library, frontend architecture, and development workflow.

### ⚙️ I'm Working on the Backend
**Start Here**: [server/docs/README.md](../server/docs/README.md)  
Flask API, SQLite storage, and backend architecture.

### 🔌 I'm Integrating an Agent
Use the [bundled Skill](../pilotdeck-skill/SKILL.md) to review tasks, coordinate handoffs and report results. See the [Agent API](./agent/AGENT_API.md) for HTTP integrations.

### 📡 I Need API Documentation
**Start Here**: [server/docs/API_REFERENCE.md](../server/docs/API_REFERENCE.md)  
Quick reference for all REST API endpoints with curl examples.

### 🔧 I'm Managing Operations
**Start Here**: [server/docs/DEPLOYMENT.md](../server/docs/DEPLOYMENT.md)  
Production deployment, systemd configuration, backups, and troubleshooting.

### 🗄️ I Need Database Operations
**Start Here**: [server/docs/DATABASE.md](../server/docs/DATABASE.md)  
Backup, restore, migration, and database procedures.

---

## 📚 Complete Documentation List

### Core Technical Documentation

| Document | Purpose | Audience |
|----------|---------|----------|
| [ARCHITECTURE.md](./ARCHITECTURE.md) | Complete system architecture | All developers |
| [ARCHITECTURE.zh-CN.md](./ARCHITECTURE.zh-CN.md) | 完整系统架构（中文） | 中文开发者 |
| [Frontend Guide](../frontend/docs/README.md) | Frontend developer portal | Frontend developers |
| [Backend Guide](../server/docs/README.md) | Backend developer portal | Backend developers |

### Frontend Details

| Document | Purpose | Audience |
|----------|---------|----------|
| [Frontend Architecture](../frontend/docs/ARCHITECTURE.md) | Vue 3 architecture details | Frontend developers |
| [Components Guide](../frontend/docs/COMPONENTS.md) | UI component library | Frontend developers |

### Backend Details

| Document | Purpose | Audience |
|----------|---------|----------|
| [Backend Architecture](../server/docs/ARCHITECTURE.md) | Flask architecture details | Backend developers |
| [API Reference](../server/docs/API_REFERENCE.md) | REST API quick reference | All developers |
| [Deployment Guide](../server/docs/DEPLOYMENT.md) | Production deployment | DevOps/SysAdmin |
| [Database Ops](../server/docs/DATABASE.md) | DB schema & operations | Backend/DevOps |
| [Authentication](../server/docs/AUTHENTICATION.md) | Auth system details | Backend developers |

### Agent Integration

| Document | Purpose | Audience |
|----------|---------|----------|
| [AGENT_API.md](./agent/AGENT_API.md) | Agent integration guide (EN) | Agent developers |
| [AGENT_API.zh-CN.md](./agent/AGENT_API.zh-CN.md) | Agent 集成指南（中文） | Agent 开发者 |
| [PILOTDECK_SKILL.md](./agent/PILOTDECK_SKILL.md) | Install and use the bundled Skill | Agent operators |
| [PILOTDECK_SKILL.zh-CN.md](./agent/PILOTDECK_SKILL.zh-CN.md) | 安装、巡检、执行与验收 | 主管与项目 Agent |
| [Supervisor workflow](../pilotdeck-skill/references/supervision.md) | Workspaces, checklist reconciliation and routing | Supervisors |
| [CI and deployment](../scripts/README.md) | Test, build and release | Maintainers |

---

## 🔍 Quick References

### Common Tasks

**How do I...**

- **Create a new project via API?**  
  → [API_REFERENCE.md](../server/docs/API_REFERENCE.md)

- **Understand the component hierarchy?**  
  → [COMPONENTS.md](../frontend/docs/COMPONENTS.md)

- **Integrate an agent with optimistic locking?**  
  → [AGENT_API.md](./agent/AGENT_API.md)

- **Backup the database?**  
  → [DATABASE.md](../server/docs/DATABASE.md)

- **Deploy to production server?**  
  → [DEPLOYMENT.md](../server/docs/DEPLOYMENT.md)

- **Configure systemd service?**  
  → [DEPLOYMENT.md](../server/docs/DEPLOYMENT.md#systemd-service-configuration)

- **Add a new Vue component?**  
  → [COMPONENTS.md](../frontend/docs/COMPONENTS.md)

- **Understand how tasks, approvals and reports are stored?**
  → [ARCHITECTURE.md](./ARCHITECTURE.md)

### Technology Stack Quick Links

- **Backend**: Flask + SQLite (WAL mode)
- **Frontend**: Vue 3 + Pinia + Vite + TypeScript
- **Styling**: CSS Variables (Design Tokens)
- **API**: RESTful with optimistic concurrency control
- **Auth**: Session cookies (UI) + Token headers (Admin/Agent)

---

## 📖 Learning Path

### For New Contributors

1. **Start**: Read [ARCHITECTURE.md](./ARCHITECTURE.md) (15 min)
2. **Frontend**: Explore [Frontend Guide](../frontend/docs/README.md) (10 min)
3. **Backend**: Explore [Backend Guide](../server/docs/README.md) (10 min)
4. **Build**: Create your first feature!

### For Agent Developers

1. [Verify the Agent role and scope](../pilotdeck-skill/references/authentication.md).
2. [Identify the project and execution session](../pilotdeck-skill/references/projects.md).
3. [Review task ownership and allowed actions](../pilotdeck-skill/references/tasks.md).
4. [Handle approvals](../pilotdeck-skill/references/approvals.md) and [verify deliveries](../pilotdeck-skill/references/reports.md).

---

## 🤝 Contributing to Documentation

### Documentation Standards

- **Keep it concise**: Developers are busy
- **Show examples**: Code speaks louder than words
- **Stay current**: Update docs when code changes
- **Bilingual support**: Provide EN + zh-CN versions when possible

---

## 📞 Need Help?

- **Found a bug in docs?** → Open a GitHub Issue
- **Want to improve docs?** → Submit a Pull Request
- **Have questions?** → Contact the maintainers
