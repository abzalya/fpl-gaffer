import { Gaffer } from "@/components/Gaffer";
import { SiteHeader } from "@/components/identity/SiteHeader";

export default function Home() {
  return (
    <div className="page">
      <SiteHeader/>
      <Gaffer/>
    </div>
  );
}
