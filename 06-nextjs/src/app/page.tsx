import { Gaffer } from "@/components/Gaffer";
import { SiteHeader } from "@/components/identity/SiteHeader";
import { SITES } from "@/lib/sites";

export default function Home() {
  return (
    <div className="page">
      <SiteHeader site={SITES.portfolio}/>
      <Gaffer sites={SITES}/>
    </div>
  );
}
