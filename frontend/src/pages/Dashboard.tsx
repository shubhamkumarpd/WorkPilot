import { useAuth } from "../auth";
import { fullName } from "../format";
import AttendanceCard from "./AttendanceCard";

export default function Dashboard() {
  const { user } = useAuth();
  return (
    <>
      <h1>Hello, {user ? fullName(user) : ""}</h1>
      <AttendanceCard />
    </>
  );
}
