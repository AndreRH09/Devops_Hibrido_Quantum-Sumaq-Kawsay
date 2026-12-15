"use client";
import { useActionState } from "react";
import { login } from "./actions";

export default function Login() {
  const [error, action, pending] = useActionState(login, null);
  return (
    <main className="login">
      <form action={action} className="pass">
        <div className="pass-sign">
          <span className="gate-mark" aria-hidden>P1</span>
          <h1>Sumaq Kawsay</h1>
          <p>Asignación de vuelos a puertas con un solver híbrido</p>
        </div>
        <div className="pass-body">
          <fieldset className="segmented">
            <legend>Cuenta</legend>
            <label><input type="radio" name="role" value="demo" defaultChecked /><span>Usuario final</span></label>
            <label><input type="radio" name="role" value="devops" /><span>Administrador DevOps</span></label>
          </fieldset>
          <label className="field">
            Contraseña
            <input type="password" name="password" autoComplete="current-password" required autoFocus
              aria-invalid={!!error} aria-describedby="login-error" />
          </label>
          <p id="login-error" role="alert" className="error" data-show={!!error}>{error}</p>
          <button className="primary" disabled={pending}>{pending ? "Entrando…" : "Entrar"}</button>
        </div>
      </form>
    </main>
  );
}
