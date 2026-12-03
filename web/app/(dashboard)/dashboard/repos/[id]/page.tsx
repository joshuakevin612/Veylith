import { Suspense } from "react";

import { RepoDetail } from "@/components/dashboard/repo-detail";
import { Loading } from "@/components/dashboard/ui";

export default function RepoPage({ params }: PageProps<"/dashboard/repos/[id]">) {
  return (
    <Suspense fallback={<Loading />}>
      {params.then(({ id }) => (
        <RepoDetail id={id} />
      ))}
    </Suspense>
  );
}
