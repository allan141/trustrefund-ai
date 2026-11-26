import { detectConcordiumProvider } from "@concordium/browser-wallet-api-helpers";
import { AccountTransactionType, DataBlob } from "@concordium/web-sdk";
import { GENESIS, OWNER } from "./testnet.js";

const file = document.querySelector("#handoff");
const connect = document.querySelector("#connect");
const review = document.querySelector("#review");
const details = document.querySelector("#details");
const status = document.querySelector("#status");
let wallet;
let digest;
let busy = false;
let submitted = false;

function update() {
    connect.disabled = busy || submitted;
    file.disabled = busy || submitted;
    review.disabled = busy || submitted || !wallet || !digest;
}

file.addEventListener("change", async () => {
    digest = undefined;
    busy = true;
    update();
    try {
        const selected = file.files[0];
        if (!selected || selected.size > 1024) throw new Error("Select the unsigned handoff JSON.");
        const handoff = JSON.parse(await selected.text());
        if (handoff.network !== "testnet" || handoff.sender !== OWNER ||
            handoff.transaction_type !== "registerData" || !/^[0-9a-f]{64}$/.test(handoff.data_hex)) {
            throw new Error("Unexpected Testnet handoff.");
        }
        digest = handoff.data_hex;
        details.textContent = digest;
        const saved = localStorage.getItem(`trustrefund-audit:${digest}`);
        if (saved && /^[0-9a-f]{64}$/i.test(saved)) {
            submitted = true;
            status.textContent = `Already submitted. Attach this public transaction hash: ${saved}`;
        } else {
            status.textContent = "Handoff loaded.";
        }
    } catch (error) {
        digest = undefined;
        details.textContent = "";
        status.textContent = error.message;
    } finally {
        busy = false;
        update();
    }
});

async function confirmNetwork(provider) {
    const chain = await provider.getSelectedChain();
    if (chain?.toLowerCase().replace(/^0x/, "") !== GENESIS) throw new Error("Select Concordium Testnet.");
}

connect.addEventListener("click", async () => {
    wallet = undefined;
    busy = true;
    update();
    try {
        const provider = await detectConcordiumProvider(5000);
        await confirmNetwork(provider);
        const selected = await provider.getMostRecentlySelectedAccount();
        if (selected !== OWNER) await provider.requestAccounts();
        if (await provider.getMostRecentlySelectedAccount() !== OWNER) throw new Error("Select the registered owner.");
        wallet = provider;
        status.textContent = "Testnet owner connected.";
    } catch (error) {
        status.textContent = error.message;
    } finally {
        busy = false;
        update();
    }
});

review.addEventListener("click", async () => {
    busy = true;
    update();
    try {
        await confirmNetwork(wallet);
        if (await wallet.getMostRecentlySelectedAccount() !== OWNER) throw new Error("The owner account changed.");
        const bytes = Uint8Array.from(digest.match(/../g), hex => Number.parseInt(hex, 16));
        status.textContent = "Review the 32-byte RegisterData payload and fee in the wallet.";
        const hash = await wallet.sendTransaction(OWNER, AccountTransactionType.RegisterData, { data: new DataBlob(bytes.buffer) });
        if (!/^[0-9a-f]{64}$/i.test(hash)) throw new Error("The wallet did not return a valid transaction hash.");
        submitted = true;
        status.textContent = `Submitted. Attach this public transaction hash to the audit record: ${hash}`;
        try {
            localStorage.setItem(`trustrefund-audit:${digest}`, hash);
        } catch {
            // The displayed hash remains available if browser storage is restricted.
        }
    } catch (error) {
        wallet = undefined;
        status.textContent = `${error.message} Check wallet activity and close any existing prompt before reconnecting.`;
    } finally {
        busy = false;
        update();
    }
});
