import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api, type Service } from "./client";

export function useGet<T>(service: Service, path: string, enabled = true) {
  return useQuery({ queryKey: [service, path], queryFn: () => api<T>(service, path), enabled });
}

/** Any successful change refreshes everything shown: simple, and fast enough at this size. */
export function useSend<V = void, T = unknown>(run: (value: V) => Promise<T>, done?: (result: T) => void) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: run,
    onSuccess: async (result) => {
      await client.invalidateQueries();
      done?.(result);
    },
  });
}
