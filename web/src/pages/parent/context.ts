import { useOutletContext } from 'react-router-dom'
import type { Loaded } from '../../lib/hooks'
import type { Portal } from '../../lib/types'

/** The family's data, loaded once by the portal layout and shared by its pages. */
export interface PortalContext {
  portal: Portal
  reload: Loaded<Portal>['reload']
}

export const usePortal = () => useOutletContext<PortalContext>()
