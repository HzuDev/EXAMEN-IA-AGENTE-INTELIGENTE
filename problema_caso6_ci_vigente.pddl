;; Caso 6: solicitante mayor de 18 con CI vigente (sin certificados ni pago)
;; Debe planificar 6 acciones omitiendo renovar-ci
(define (problem caso6-ci-vigente)
  (:domain segip-licencia-p)
  (:init (mayor-18) (ci-vigente))
  (:goal (licencia-emitida)))
