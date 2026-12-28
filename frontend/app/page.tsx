import Link from "next/link";
import { Button } from "@/components/ui/button";
import { hasEnvVars } from "@/utils/supabase/check-env-vars";

export default function Home() {
  return (
    <section className="flex max-w-xl flex-col items-center gap-6 py-12 text-center">
      <h1 className="text-4xl font-bold tracking-tight">
        Find a promo code in your inbox
      </h1>
      <p className="text-lg text-muted-foreground">
        Coupn reads your latest Gmail promotions, including offers printed in
        images. Search by store or category, check the expiry date and copy
        the code at checkout.
      </p>
      {hasEnvVars && (
        <Button asChild>
          <Link href="/sign-in">Sign in to Coupn</Link>
        </Button>
      )}
    </section>
  );
}
