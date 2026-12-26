import { useState } from "react";
import { useNavigate } from "react-router-dom";

import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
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
    <div className="flex min-h-screen items-center justify-center bg-gradient-to-br from-teal-50 via-background to-indigo-50 dark:from-slate-900 dark:to-slate-950">
      <Card className="w-full max-w-sm">
        <CardHeader>
          <div className="mb-2 flex h-10 w-10 items-center justify-center rounded-lg bg-primary text-lg font-bold text-primary-foreground">O</div>
          <CardTitle>Sign in to OpsMind</CardTitle>
          <CardDescription>Credentials are configured in the .env file.</CardDescription>
        </CardHeader>
        <CardContent>
          <form onSubmit={submit} className="space-y-3">
            <div className="space-y-1"><Label>Username</Label><Input value={username} onChange={(e) => setU(e.target.value)} /></div>
            <div className="space-y-1"><Label>Password</Label><Input type="password" value={password} onChange={(e) => setP(e.target.value)} /></div>
            {err && <div className="text-sm text-red-600">{err}</div>}
            <Button type="submit" className="w-full">Sign in</Button>
          </form>
        </CardContent>
      </Card>
    </div>
  );
}
