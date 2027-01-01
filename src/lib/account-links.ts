// People manage their packages, orgs and tokens here. It is the `accounts`
// Worker in zed-infra.
export const SIGN_IN_URL = "https://app.zpkg.net/";
export const PACKAGES_URL = "https://app.zpkg.net/packages";

export const accountJourneys = [
  {
    id: "individual",
    title: "For individuals",
    audience: "Your next project",
    description: "Install packages without an account. Sign in when you want to publish your own.",
    details: [
      "Sign in with GitHub. There is no password to create.",
      "Claim an org name on the website or with the CLI before you publish.",
      "Make a token for each computer, and revoke it at any time.",
    ],
  },
  {
    id: "organization",
    title: "For organizations",
    audience: "A place for your team",
    description: "Claim your organization's name and publish its packages under it.",
    details: [
      "The person who claims an org owns it. Adding other members is not available yet.",
      "Give CI a token that works for one org only and expires.",
      "A company email domain alone never grants access.",
    ],
  },
] as const;
