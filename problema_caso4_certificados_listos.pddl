;; Caso 4: solicitante mayor de 18 con CI vigente y los 3 certificados ya obtenidos
;; Debe planificar solo el pago en entidad financiera y el tramite final en SEGIP (2 acciones)
(define (problem caso4-certificados-listos)
  (:domain segip-licencia-p)
  (:init (mayor-18) (ci-vigente) (cert-antecedentes) (cert-medico) (cert-conduccion))
  (:goal (licencia-emitida)))
