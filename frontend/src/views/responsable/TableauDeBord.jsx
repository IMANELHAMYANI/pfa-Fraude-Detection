import { useAuth } from '../../context/AuthContext'
import TableauDeBord from '../commun/TableauDeBord'

/** Le même tableau de bord que l'analyste, restreint par l'API à l'agence du responsable (lecture seule). */
export default function TableauDeBordResponsable() {
  const { user, agenceName } = useAuth()
  return (
    <TableauDeBord base="/responsable" titre={agenceName(user.agence)}
      sousTitre="Alertes et notifications des clients de votre agence — consultation uniquement" />
  )
}
