import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { Activity, ArrowRight, ShieldCheck, Sparkles } from "lucide-react";

import { Button } from "@/components/ui/button";
import { Input, Label } from "@/components/ui/input";
import { auth } from "@/lib/api";

export default function LoginPage() {
  const nav = useNavigate();
  const [username, setU] = useState("admin");
  const [password, setP] = useState("");
  const [err, setErr] = useState("");
  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    setErr("");
    const res = await fetch("/api/auth/login/", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ username, password }) });
    if (!res.ok) return setErr("Invalid username or password");
    const d = await res.json();
    auth.set(d.access, d.refresh);
    nav("/");
  };
  return (
    <div className="ops-login">
      <div className="ops-login-shell">
        <section className="ops-login-hero">
          <div className="ops-login-brand">
          <div className="ops-login-mark">O</div>
          <div>
            <div className="ops-login-brand-name">OpsMind</div>
            <div className="ops-login-brand-caption">Engineering intelligence</div>
          </div>
          </div>
          <div className="ops-login-copy">
          <div className="ops-login-eyebrow"><Sparkles size={14} /> A calmer way to solve complex incidents</div>
          <h1 className="ops-login-headline">See the signal.<br /><span>Find your way forward.</span></h1>
          <p className="ops-login-lede">Bring investigations, operational knowledge, and thoughtful decisions together in one clear workspace.</p>
          </div>
          <div className="ops-login-points">
          <div className="ops-login-point"><Activity size={17} /> Evidence-grounded investigations</div>
          <div className="ops-login-point"><ShieldCheck size={17} /> Policy-aware actions and approvals</div>
          </div>
          <div className="ops-login-footnote">A little more clarity for the work that matters.</div>
        </section>
        <section className="ops-login-panel">
          <div className="ops-login-form-wrap">
          <div className="ops-login-kicker">Your workspace</div>
          <h2 className="ops-login-title">Welcome back</h2>
          <p className="ops-login-description">Sign in to pick up where your team left off.</p>
          <form onSubmit={submit} className="ops-login-form">
            <div className="ops-login-field">
              <Label htmlFor="username">Username</Label>
              <Input id="username" name="username" autoComplete="username" required value={username} onChange={(e) => setU(e.target.value)} />
            </div>
            <div className="ops-login-field">
              <Label htmlFor="password">Password</Label>
              <Input id="password" name="password" type="password" autoComplete="current-password" required value={password} onChange={(e) => setP(e.target.value)} />
            </div>
            {err && <div className="ops-login-error" role="alert">{err}</div>}
            <Button type="submit" className="ops-login-submit w-full">Sign in <ArrowRight size={17} /></Button>
          </form>
          </div>
        </section>
      </div>
    </div>
  );
}
