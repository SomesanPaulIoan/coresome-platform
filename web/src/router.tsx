import React, {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useState
} from "react";

type RouterValue = {
  location: string;
  pathname: string;
  query: URLSearchParams;
  navigate: (to: string, options?: { replace?: boolean }) => void;
};

const RouterContext = createContext<RouterValue | null>(null);

export function RouterProvider({ children }: { children: React.ReactNode }) {
  const read = () => window.location.pathname + window.location.search;
  const [location, setLocation] = useState(read);

  useEffect(() => {
    const update = () => setLocation(read());
    window.addEventListener("popstate", update);
    return () => window.removeEventListener("popstate", update);
  }, []);

  const navigate = useCallback(
    (to: string, options?: { replace?: boolean }) => {
      const url = new URL(to, window.location.origin);
      if (url.origin !== window.location.origin) {
        window.location.assign(url.toString());
        return;
      }
      if (options?.replace) {
        window.history.replaceState({}, "", url.pathname + url.search + url.hash);
      } else {
        window.history.pushState({}, "", url.pathname + url.search + url.hash);
      }
      setLocation(url.pathname + url.search + url.hash);
      window.scrollTo({ top: 0, behavior: "instant" as ScrollBehavior });
    },
    []
  );

  const value = useMemo(() => {
    const url = new URL(location, window.location.origin);
    return {
      location,
      pathname: url.pathname.replace(/\/+$/, "") || "/",
      query: url.searchParams,
      navigate
    };
  }, [location, navigate]);

  return (
    <RouterContext.Provider value={value}>{children}</RouterContext.Provider>
  );
}

export function useRouter(): RouterValue {
  const value = useContext(RouterContext);
  if (!value) throw new Error("useRouter must be used inside RouterProvider");
  return value;
}

type LinkProps = React.AnchorHTMLAttributes<HTMLAnchorElement> & {
  to: string;
};

export function Link({ to, onClick, ...props }: LinkProps) {
  const { navigate } = useRouter();
  return (
    <a
      href={to}
      onClick={(event) => {
        onClick?.(event);
        if (
          event.defaultPrevented ||
          event.button !== 0 ||
          event.metaKey ||
          event.ctrlKey ||
          event.shiftKey ||
          event.altKey
        ) {
          return;
        }
        const target = event.currentTarget;
        if (target.target === "_blank") return;
        event.preventDefault();
        navigate(to);
      }}
      {...props}
    />
  );
}
