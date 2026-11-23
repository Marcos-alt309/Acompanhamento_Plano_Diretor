document.querySelectorAll("[data-programacao]").forEach((bloco) => {
    const radios = bloco.querySelectorAll('input[name="tipo"]');
    const inicio = bloco.querySelector('select[name="ano_inicio"]');
    const fim = bloco.querySelector('select[name="ano_fim"]');
    const intervalo = bloco.querySelector('select[name="intervalo"]');
    const campoIntervalo = bloco.querySelector("[data-so-recorrente]");
    const rotuloFim = bloco.querySelector("[data-rotulo-fim]");
    const caixas = bloco.querySelectorAll("[data-ano]");
    const campoPrazo =  bloco.form ? bloco.form.querySelector("[data-so-continua]") : null;

    function anosProgramados(recorrente) {
        const passo = recorrente ? Number(intervalo.value) : 1;
        const anos = [];
        for (let a = Number(inicio.value); a <= Number(fim.value); a += passo) {
            anos.push(a);
        }
        return anos;
    }

    function atualizar() {
        const recorrente = bloco.querySelector('input[name="tipo"]:checked').value === "recorrente";
    
        campoIntervalo.hidden = !recorrente;
        if (campoPrazo) campoPrazo.hidden = recorrente;
    
     rotuloFim.textContent = recorrente ? "Repetir até" : "Ano de término";

        const anos = anosProgramados(recorrente);
        caixas.forEach((caixa) => {
            caixa.classList.toggle("programado", anos .includes(Number(caixa.dataset.ano)));
        });
    }

    radios.forEach((radio) => radio.addEventListener("change", atualizar));
    [inicio, fim, intervalo].forEach((campo) => campo.addEventListener("change", atualizar));

    atualizar();
});