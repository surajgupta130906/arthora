import { BookOpenCheck, RefreshCw } from "lucide-react";

export type ZohoSetup={
  state:"configured"|"inactive"|"disabled"|"invalid"|"owner_only";
  accounts:{account_id:number;automatic_renewal:boolean}[];
};

const messages={
  inactive:"No mapped account is active in this workspace. Check the destination in Cash accounts.",
  disabled:"No Zoho account is configured here. Connect an account to enable scheduled checks, or import a CSV.",
  invalid:"The server could not read the Zoho settings. Ask the operator to check the account mappings and credentials.",
  owner_only:"Only the workspace owner can import from Zoho Books. You can still import a CSV.",
  configured:"Choose a linked account and preview up to 31 days. Arthora checks Zoho again before posting here.",
};

type Props={
  data?:ZohoSetup; loading:boolean; busy:boolean; retry:()=>void;
  orgId:number; account:number; accounts:{id:number;name:string}[];
};

export default function ZohoStatus({data,loading,busy,retry,orgId,account,accounts}:Props){
  const current=data?.accounts.find(a=>a.account_id===account);
  return <div className="zoho-info">
    <div className="ins-tools">
      <h3><BookOpenCheck size={18}/> Zoho Books India · Read only</h3>
      {data?.state!=="owner_only" && <button className="ws-link" disabled={busy||loading} onClick={retry}>
        <RefreshCw size={14}/> Recheck setup</button>}
    </div>
    <p className="ws-help" role="status">{loading?"Checking server settings…":data?messages[data.state]:
        "Couldn’t load server settings. Recheck setup or switch to CSV."}</p>
    {current && <small>{current.automatic_renewal?"Automatic access renewal":"Manual access renewal"} · Scheduled checks, preview and confirmation read from Zoho.</small>}
    {data && data.state!=="owner_only" && <details>
      <summary>Connection setup</summary>
      <p>Give your server operator the workspace and destination IDs below. Keep Zoho credentials on the server.</p>
      <p><b>Workspace #{orgId}</b></p>
      {accounts.map(a=><p key={a.id}>{a.name} · Account #{a.id}</p>)}
      <a href="https://github.com/surajgupta130906/arthora/blob/feature/iteration-6-3/docs/ITERATION_6_3.md" target="_blank" rel="noreferrer" className="ws-link">Read the setup guide ↗</a>
    </details>}
  </div>;
}
