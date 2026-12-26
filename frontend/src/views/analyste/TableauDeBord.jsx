import { Link } from 'react-router-dom'
import { Bot } from 'lucide-react'
import TableauDeBord from '../commun/TableauDeBord'

export default function TableauDeBordAnalyste() {
  return (
    <TableauDeBord base="/analyste" titre="Tableau de bord"
      sousTitre="Opérations analysées et alertes de toute la banque, par rapport à la date des données"
      actions={<Link className="btn btn-primary" to="/analyste/assistant"><Bot size={15} />Assistant IA</Link>} />
  )
}
