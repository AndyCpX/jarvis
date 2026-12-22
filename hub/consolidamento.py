"""Consolidamento periodico della memoria: il compito pianificato rilegge le note recenti e
propone fatti stabili con proponi_modifica. Non scrive nulla: ogni proposta va approvata con /accetta.

Come si usa: un compito pianificato di tipo 'agente' con contenuto = ISTRUZIONE_CONSOLIDAMENTO.
Esempio (da creare con schedule_create, dopo conferma dell'utente):
    nome='consolida-memoria', orario='03:30', giorni=['lun','mar','mer','gio','ven','sab','dom'],
    tipo='agente', contenuto=ISTRUZIONE_CONSOLIDAMENTO
"""

ISTRUZIONE_CONSOLIDAMENTO = (
    "Consolidamento della memoria. Passi:\n"
    "1. Chiama memoria_recente con giorni=7 per leggere le note degli ultimi giorni.\n"
    "2. Tieni solo i fatti stabili sulla persona o sull'ambiente (preferenze, dati, configurazioni, "
    "decisioni durature), che emergono da un messaggio dell'utente o da un risultato di tool.\n"
    "3. Scarta episodi, date, umori, deduzioni dal tono e cose già presenti in USER.md o MEMORY.md.\n"
    "4. Per ogni fatto tenuto, chiama proponi_modifica: in USER.md se riguarda la persona, "
    "in MEMORY.md se riguarda ambiente e strumenti. Un fatto in una frase, senza date.\n"
    "5. Proponi al massimo 5 fatti. Se non c'è nulla di nuovo, non proporre nulla.\n"
    "6. Rispondi con una riga: quante proposte hai fatto, oppure 'Nessuna proposta'. "
    "Non elencare il contenuto delle note."
)
