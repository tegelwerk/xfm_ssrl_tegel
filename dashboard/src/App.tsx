import { FinchAppLayout, type RouteItem } from "@blueskyproject/finch";
import InspectionPage from "./InspectionPage";
import { ProjectConstruct, ProjectSearch, ProjectsProvider } from "./ProjectsPage";
import SearchPage from "./SearchPage";
import SetupPage from "./SetupPage";

const routes: RouteItem[] = [
  { path: "/", label: "Setup", element: <SetupPage /> },
  {
    path: "/projects",
    label: "Projects",
    tabs: [
      { path: "search", label: "Search", element: <ProjectSearch /> },
      { path: "construct", label: "Construct", element: <ProjectConstruct /> },
    ],
  },
  { path: "/search", label: "Search", element: <SearchPage /> },
  { path: "/organize", label: "Organize", element: <InspectionPage /> },
];

export default function App() {
  return (
    <ProjectsProvider>
      <FinchAppLayout
        routes={routes}
        headerTitle="XFM"
        headerLogoUrl="/xfm-logo.png"
      />
    </ProjectsProvider>
  );
}
