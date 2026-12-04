import { FinchAppLayout, type RouteItem } from "@blueskyproject/finch";
import { ClassifierProvider } from "./classifiers";
import { InspectCards, InspectProvider, InspectZarr } from "./InspectPage";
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
  {
    path: "/inspect",
    label: "Inspect",
    tabs: [
      { path: "cards", label: "Cards", element: <InspectCards /> },
      { path: "zarr", label: "Zarr", element: <InspectZarr /> },
    ],
  },
];

export default function App() {
  return (
    <ProjectsProvider>
      <ClassifierProvider>
        <InspectProvider>
          <FinchAppLayout
            routes={routes}
            headerTitle="XFM"
            headerLogoUrl="/xfm-logo.png"
          />
        </InspectProvider>
      </ClassifierProvider>
    </ProjectsProvider>
  );
}
