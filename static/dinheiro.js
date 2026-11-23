document.querySelectorAll("input[data-dinheiro]").forEach(function(campo){
    function formatar() {
        var digitos = campo.value.replace(/\D/g, "");
        if (!digitos) {
            campo.value = "";
            return;
        }
        var numero = parseInt(digitos, 10) /100;
        campo.value = numero.toLocaleString("pt-BR", {
            minimumFractionDigits: 2,
            maximumFractionDigits: 2
        });
    }
    campo.addEventListener("input", formatar);
    formatar();
})