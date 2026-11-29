"use client";

import Link from "next/link";
import { FormEvent, useState } from "react";
import {
  Activity,
  ArrowRight,
  BookOpen,
  Bot,
  Check,
  Database,
  Globe,
  Layers,
  Menu,
  MessageSquareText,
  ShieldCheck,
  Terminal,
  Workflow,
  X,
} from "lucide-react";
import { RenoLogo } from "@/components/reno-logo";

export function RenoLanding() {
  const [mobileNav, setMobileNav] = useState(false);
  const [contactSent, setContactSent] = useState(false);

  function submitContact(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setContactSent(true);
    event.currentTarget.reset();
  }

  return (
    <div className="reno-landing">
      <div className="reno-nav-wrap">
        <header className="reno-nav">
          <Link href="/" aria-label="RENO AI">
            <RenoLogo size={30} />
          </Link>
          <nav className="reno-nav-links" aria-label="Primary">
            <a href="#product">Product</a>
            <a href="#pricing">Pricing</a>
            <a href="#docs">Docs</a>
            <a href="#reviews">Reviews</a>
            <a href="#contact">Contact</a>
          </nav>
          <div className="reno-nav-actions">
            <Link href="/login" className="button ghost">Sign In</Link>
            <Link href="/login" className="button primary">Get Started</Link>
          </div>
          <button
            type="button"
            className="reno-mobile-toggle"
            aria-label={mobileNav ? "Close menu" : "Open menu"}
            onClick={() => setMobileNav((v) => !v)}
          >
            {mobileNav ? <X size={18} strokeWidth={1.5} /> : <Menu size={18} strokeWidth={1.5} />}
          </button>
        </header>
        {mobileNav && (
          <div style={{ padding: "12px 24px 20px", borderTop: "1px solid var(--line)", display: "flex", flexDirection: "column", gap: 12 }}>
            <a href="#product" onClick={() => setMobileNav(false)}>Product</a>
            <a href="#pricing" onClick={() => setMobileNav(false)}>Pricing</a>
            <a href="#docs" onClick={() => setMobileNav(false)}>Docs</a>
            <a href="#reviews" onClick={() => setMobileNav(false)}>Reviews</a>
            <a href="#contact" onClick={() => setMobileNav(false)}>Contact</a>
            <div style={{ display: "flex", gap: 8, paddingTop: 8 }}>
              <Link href="/login" className="button ghost" style={{ flex: 1 }}>Sign In</Link>
              <Link href="/login" className="button primary" style={{ flex: 1 }}>Get Started</Link>
            </div>
          </div>
        )}
      </div>

      <section className="reno-hero">
        <div className="reno-hero-copy">
          <span className="reno-hero-kicker">
            <span className="live-dot" /> Enterprise AI Agent Orchestration
          </span>
          <h1>One Platform. Infinite AI Possibilities.</h1>
          <p>
            Build, deploy, and manage intelligent AI agents for every business. Automate workflows, empower your team, and transform the way your company works — all from one powerful platform.
          </p>
          <div className="reno-hero-actions">
            <Link href="/login" className="button primary">
              Build Your First Agent <ArrowRight size={16} strokeWidth={1.5} />
            </Link>
            <a href="#product" className="button secondary">Explore Platform</a>
          </div>
          <div className="reno-hero-meta">
            <span><ShieldCheck size={16} strokeWidth={1.5} /> Encrypted key vault</span>
            <span><Globe size={16} strokeWidth={1.5} /> Omnichannel &amp; custom portals</span>
            <span><Activity size={16} strokeWidth={1.5} /> Real-time telemetry</span>
          </div>
        </div>

        <div className="reno-orch" aria-label="Multi-agent orchestration preview">
          <div className="reno-orch-head">
            <span className="reno-orch-title">
              <Workflow size={16} strokeWidth={1.5} /> RENO Orchestration Mesh
            </span>
            <span className="reno-orch-badge">LIVE PIPELINE</span>
          </div>
          <div className="reno-orch-flow">
            <div className="reno-orch-node active">
              <div className="reno-orch-node-left">
                <span className="reno-orch-icon"><Bot size={16} strokeWidth={1.5} /></span>
                <div>
                  <strong>Triage &amp; Intent Router</strong>
                  <small>Classifies channel context &amp; selects specialist agent</small>
                </div>
              </div>
              <span className="reno-orch-stat">14 ms</span>
            </div>
            <div className="reno-orch-grid">
              <div className="reno-orch-node">
                <div className="reno-orch-node-left">
                  <span className="reno-orch-icon"><Database size={16} strokeWidth={1.5} /></span>
                  <div>
                    <strong>Knowledge Agent</strong>
                    <small>Vector RAG &amp; policy lookup</small>
                  </div>
                </div>
                <span className="reno-orch-stat">0.94</span>
              </div>
              <div className="reno-orch-node">
                <div className="reno-orch-node-left">
                  <span className="reno-orch-icon"><Terminal size={16} strokeWidth={1.5} /></span>
                  <div>
                    <strong>Workflow Agent</strong>
                    <small>MCP &amp; HTTP tool execution</small>
                  </div>
                </div>
                <span className="reno-orch-stat">200 OK</span>
              </div>
            </div>
            <div className="reno-orch-node">
              <div className="reno-orch-node-left">
                <span className="reno-orch-icon"><MessageSquareText size={16} strokeWidth={1.5} /></span>
                <div>
                  <strong>Escalation &amp; Handoff Guard</strong>
                  <small>Routes edge cases to human operators in Client Portal</small>
                </div>
              </div>
              <span className="reno-orch-stat">SLA 99.9%</span>
            </div>
          </div>
          <div className="reno-orch-foot">
            <span>Channels: WhatsApp · Web · Voice · Social</span>
            <span>4 agents synced</span>
          </div>
        </div>
      </section>

      <section id="product" className="reno-section">
        <div className="reno-section-head">
          <span>Product</span>
          <h2>Everything needed to run production AI agents</h2>
          <p>
            From knowledge indexing and custom MCP toolchains to multi-channel deployment and client portals, RENO AI unifies the entire agent lifecycle.
          </p>
        </div>
        <div className="reno-grid-3">
          <article className="reno-card">
            <span className="reno-card-icon"><Bot size={18} strokeWidth={1.5} /></span>
            <h3>Visual Agent Builder</h3>
            <p>Configure system instructions, model routing, response cadence, and guardrails in a guided 5-step studio.</p>
          </article>
          <article className="reno-card">
            <span className="reno-card-icon"><Database size={18} strokeWidth={1.5} /></span>
            <h3>Grounded Knowledge Base</h3>
            <p>Upload PDFs, Q&amp;A pairs, and media assets with automatic chunking, vector embeddings, and citation tracking.</p>
          </article>
          <article className="reno-card">
            <span className="reno-card-icon"><Workflow size={18} strokeWidth={1.5} /></span>
            <h3>Automated Workflows &amp; Tools</h3>
            <p>Connect external APIs via HTTP tools or MCP servers, trigger follow-ups, and define human escalation rules.</p>
          </article>
          <article className="reno-card">
            <span className="reno-card-icon"><MessageSquareText size={18} strokeWidth={1.5} /></span>
            <h3>Unified Omnichannel Inbox</h3>
            <p>Operate WhatsApp, Web Chat, Voice, Telegram, Instagram, and Messenger threads with instant AI-to-human takeover.</p>
          </article>
          <article className="reno-card">
            <span className="reno-card-icon"><Layers size={18} strokeWidth={1.5} /></span>
            <h3>White-Label Client Portals</h3>
            <p>Deliver branded client workspaces on custom domains with role-based teams, canned replies, and contact management.</p>
          </article>
          <article className="reno-card">
            <span className="reno-card-icon"><Activity size={18} strokeWidth={1.5} /></span>
            <h3>Cost &amp; Operations Telemetry</h3>
            <p>Track token consumption, per-reply cost, resolution rates, and first-response latency across every workspace.</p>
          </article>
        </div>
      </section>

      <section id="pricing" className="reno-section">
        <div className="reno-section-head">
          <span>Pricing</span>
          <h2>Predictable plans built for scale</h2>
          <p>Start with your own model keys and expand across workspaces, channels, and dedicated client portals.</p>
        </div>
        <div className="reno-grid-3">
          <article className="reno-price-card">
            <div>
              <h3>Starter</h3>
              <p style={{ margin: "4px 0 0", color: "var(--muted)", fontSize: 13 }}>For solo builders and small teams</p>
            </div>
            <div className="reno-price-figure">$49 <small>/ month</small></div>
            <ul className="reno-price-list">
              <li><Check size={15} strokeWidth={1.5} /> Up to 5 active AI agents</li>
              <li><Check size={15} strokeWidth={1.5} /> Web chat &amp; WhatsApp channels</li>
              <li><Check size={15} strokeWidth={1.5} /> Knowledge base &amp; Q&amp;A studio</li>
              <li><Check size={15} strokeWidth={1.5} /> Bring your own LLM keys</li>
            </ul>
            <Link href="/login" className="button secondary full">Get Started</Link>
          </article>

          <article className="reno-price-card featured">
            <div>
              <h3>Growth</h3>
              <p style={{ margin: "4px 0 0", color: "var(--muted)", fontSize: 13 }}>For agencies and multi-brand operators</p>
            </div>
            <div className="reno-price-figure">$149 <small>/ month</small></div>
            <ul className="reno-price-list">
              <li><Check size={15} strokeWidth={1.5} /> Unlimited AI agents &amp; workspaces</li>
              <li><Check size={15} strokeWidth={1.5} /> Branded client portals &amp; custom domains</li>
              <li><Check size={15} strokeWidth={1.5} /> MCP servers, HTTP tools &amp; voice agents</li>
              <li><Check size={15} strokeWidth={1.5} /> Full cost &amp; SLA analytics</li>
            </ul>
            <Link href="/login" className="button primary full">Build Your First Agent</Link>
          </article>

          <article className="reno-price-card">
            <div>
              <h3>Enterprise</h3>
              <p style={{ margin: "4px 0 0", color: "var(--muted)", fontSize: 13 }}>Dedicated infrastructure and compliance</p>
            </div>
            <div className="reno-price-figure">Custom</div>
            <ul className="reno-price-list">
              <li><Check size={15} strokeWidth={1.5} /> Self-hosted or dedicated VPC</li>
              <li><Check size={15} strokeWidth={1.5} /> Custom SLA &amp; priority engineering</li>
              <li><Check size={15} strokeWidth={1.5} /> Granular audit &amp; RBAC controls</li>
              <li><Check size={15} strokeWidth={1.5} /> Volume telemetry export</li>
            </ul>
            <a href="#contact" className="button secondary full">Contact Sales</a>
          </article>
        </div>
      </section>

      <section id="docs" className="reno-section">
        <div className="reno-section-head">
          <span>Docs</span>
          <h2>Developer-ready architecture</h2>
          <p>Clean REST APIs, webhook events, and extensible MCP tooling designed to integrate with your stack.</p>
        </div>
        <div className="reno-grid-2">
          <article className="reno-card">
            <span className="reno-card-icon"><BookOpen size={18} strokeWidth={1.5} /></span>
            <h3>Quickstart &amp; Agent Configuration</h3>
            <p>Provision your workspace, connect your AI provider key, index domain PDFs, and test replies in the interactive playground in minutes.</p>
          </article>
          <article className="reno-card">
            <span className="reno-card-icon"><Terminal size={18} strokeWidth={1.5} /></span>
            <h3>MCP Servers &amp; Channel Webhooks</h3>
            <p>Attach Model Context Protocol endpoints, configure outbound HTTP actions, and embed the lightweight web widget on any domain.</p>
          </article>
        </div>
      </section>

      <section id="reviews" className="reno-section">
        <div className="reno-section-head">
          <span>Reviews</span>
          <h2>Trusted by high-velocity operations teams</h2>
        </div>
        <div className="reno-grid-3">
          <article className="reno-card">
            <p className="reno-quote">
              &ldquo;RENO AI replaced three separate chatbot tools for our agency. Every client gets a clean portal and we track exact token cost per reply.&rdquo;
            </p>
            <div className="reno-quote-author">
              <strong>Elena Vance</strong>
              <span>Operations Director</span>
            </div>
          </article>
          <article className="reno-card">
            <p className="reno-quote">
              &ldquo;Human handoff in the unified inbox is seamless. Our support team steps in when needed without losing conversation context.&rdquo;
            </p>
            <div className="reno-quote-author">
              <strong>Marcus Chen</strong>
              <span>Head of CX</span>
            </div>
          </article>
          <article className="reno-card">
            <p className="reno-quote">
              &ldquo;Connecting our internal CRM via MCP took twenty minutes. The agents resolve routine requests before they ever reach a queue.&rdquo;
            </p>
            <div className="reno-quote-author">
              <strong>Sofia Navarro</strong>
              <span>Automation Lead</span>
            </div>
          </article>
        </div>
      </section>

      <section id="contact" className="reno-section">
        <div className="reno-contact-box">
          <div>
            <span className="eyebrow">Contact</span>
            <h2 style={{ margin: "8px 0 12px", fontSize: 28, fontWeight: 500 }}>Talk with our team</h2>
            <p style={{ color: "var(--muted)", fontSize: 15, lineHeight: 1.6 }}>
              Need a custom enterprise deployment, dedicated onboarding, or volume pricing? Send us a note and we will respond within one business day.
            </p>
          </div>
          <form className="access-form" onSubmit={submitContact}>
            <div className="form-grid">
              <label>
                Full name
                <input name="name" required placeholder="Alex Morgan" />
              </label>
              <label>
                Work email
                <input name="email" type="email" required placeholder="alex@company.com" />
              </label>
            </div>
            <label>
              Message
              <textarea name="message" rows={3} required placeholder="Tell us about your agents and workflow volume" />
            </label>
            {contactSent && <div className="alert alert-success">Request received. Our team will follow up shortly.</div>}
            <button type="submit" className="button primary align-start">Send Message</button>
          </form>
        </div>
      </section>

      <footer className="reno-footer">
        <RenoLogo size={24} />
        <div className="reno-footer-links">
          <a href="#product">Product</a>
          <a href="#pricing">Pricing</a>
          <a href="#docs">Docs</a>
          <a href="#reviews">Reviews</a>
          <Link href="/login">Sign In</Link>
        </div>
        <span>© {new Date().getFullYear()} RENO AI. All rights reserved.</span>
      </footer>
    </div>
  );
}
