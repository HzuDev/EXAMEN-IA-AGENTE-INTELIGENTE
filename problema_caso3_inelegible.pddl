;; Caso 3: solicitante menor de 18 (no se cumple mayor-18) -> meta inalcanzable
(define (problem caso3-inelegible)
  (:domain segip-licencia-p)
  (:init)
  (:goal (licencia-emitida)))
