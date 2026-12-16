import { useAuth } from "../hooks/useAuth";

export default function FacultyDemo() {
  const { logout } = useAuth();
  return (
    <main className="container py-5">
      <h1 className="h3">Faculty demo unavailable</h1>
      <p>Sign in with your own faculty account to use the regular portal.</p>
      <button type="button" className="btn btn-outline-primary" onClick={logout}>Sign out</button>
    </main>
  );
}
